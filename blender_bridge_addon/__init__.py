# SPDX-License-Identifier: GPL-3.0-or-later
"""ArchRefine Studio v1.1.0 — Hardened Thin GPL Localhost Bridge Add-on for Blender 4.2+ / 5.x.

Architecture Note (GPL Process Isolation):
This add-on stays intentionally thin, transparent, and 100% open-source GPL-3.0-or-later.
It exposes a localhost-only JSON-RPC socket (127.0.0.1, configurable port, default 9876)
secured with a local per-user authentication token (~/.archrefine/bridge_token, chmod 0600)
so ArchRefine Studio MCP can inspect active scene metadata, switch viewport shading & cameras,
save/rollback safe checkpoints, and hot-reload refined .blends safely on Blender's UI thread.
"""

import datetime
import hmac
import json
import os
import queue
import secrets
import socket
import threading

try:
    import bpy
except ImportError:  # Allows standalone unit testing of auth/token helpers outside Blender
    bpy = None

bl_info = {
    "name": "ArchRefine Studio — Local Bridge",
    "author": "ArchRefine Studio",
    "version": (1, 1, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > ArchRefine",
    "description": "Open-source GPL localhost bridge with token auth, custom port & checkpoints for Blender 4.2+/5.x",
    "category": "3D View",
}

BRIDGE_VERSION = "1.1.0"
DEFAULT_PORT = int(os.environ.get("ARCHREFINE_BRIDGE_PORT") or os.environ.get("BLENDER_BRIDGE_PORT") or 9876)
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".archrefine")
TOKEN_FILE = os.path.join(CONFIG_DIR, "bridge_token")
CHECKPOINT_DIR = os.path.join(CONFIG_DIR, "checkpoints")

_server_socket = None
_server_thread = None
_running = False
_active_port = DEFAULT_PORT
_active_token = ""
_require_auth = os.environ.get("ARCHREFINE_BRIDGE_NO_AUTH", "").strip() not in ("1", "true", "yes")
_cmd_queue = queue.Queue()
_last_action = "Idle"


def ensure_auth_token(token_path=TOKEN_FILE, force_regenerate=False):
    """Load or generate a 32-char random hex token stored locally with 0600 permissions."""
    os.makedirs(os.path.dirname(token_path), exist_ok=True)
    if not force_regenerate and os.path.isfile(token_path):
        try:
            with open(token_path, "r", encoding="utf-8") as f:
                existing = f.read().strip()
            if len(existing) >= 16:
                return existing
        except Exception:
            pass
    token = secrets.token_hex(16)
    with open(token_path, "w", encoding="utf-8") as f:
        f.write(token + "\n")
    try:
        os.chmod(token_path, 0o600)
    except Exception:
        pass
    return token


def verify_payload_auth(payload, expected_token, require_auth=True):
    """Constant-time token verification against localhost socket payloads."""
    if not require_auth:
        return True
    if not expected_token:
        return False
    provided = str((payload or {}).get("token") or "").strip()
    if not provided:
        return False
    return hmac.compare_digest(provided, str(expected_token).strip())


def _mask_token(tok):
    if not tok or len(tok) < 8:
        return "(none)"
    return f"{tok[:4]}••••{tok[-4:]}"


def _list_checkpoints(ckpt_dir=CHECKPOINT_DIR):
    if not os.path.isdir(ckpt_dir):
        return []
    files = [
        os.path.join(ckpt_dir, fn)
        for fn in os.listdir(ckpt_dir)
        if fn.endswith(".blend")
    ]
    files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return [
        {
            "checkpoint_id": os.path.splitext(os.path.basename(p))[0],
            "filepath": p,
            "size_kb": round(os.path.getsize(p) / 1024.0, 1),
        }
        for p in files[:30]
    ]


def _set_viewport_shading(mode):
    changed = 0
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        space.shading.type = mode
                        changed += 1
    return changed


def _handle_command(payload):
    global _last_action
    if not verify_payload_auth(payload, _active_token, _require_auth):
        _last_action = "Rejected (Auth)"
        return {
            "ok": False,
            "error": (
                "Unauthorized: invalid or missing bridge token. "
                f"Pass token from {TOKEN_FILE} or set ARCHREFINE_BRIDGE_TOKEN."
            ),
        }

    action = payload.get("action")
    _last_action = str(action or "unknown")

    if action == "ping":
        return {
            "ok": True,
            "bridge_version": BRIDGE_VERSION,
            "port": _active_port,
            "auth_enabled": _require_auth,
            "blender_version": bpy.app.version_string,
            "filepath": bpy.data.filepath,
            "objects": len(bpy.data.objects),
            "materials": len(bpy.data.materials),
            "packed_images": sum(1 for img in bpy.data.images if img.packed_file),
        }
    elif action == "scene_summary":
        return {
            "ok": True,
            "filepath": bpy.data.filepath,
            "render_engine": bpy.context.scene.render.engine,
            "collections": [{"name": c.name, "objects": len(c.objects)} for c in bpy.data.collections],
            "cameras": [o.name for o in bpy.data.objects if o.type == 'CAMERA'],
            "active_camera": bpy.context.scene.camera.name if bpy.context.scene.camera else None,
        }
    elif action == "save_copy":
        dst = payload.get("filepath")
        if not dst:
            return {"ok": False, "error": "Missing filepath"}
        os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=dst, copy=True, compress=True)
        return {"ok": True, "saved_copy": dst}
    elif action == "save_checkpoint":
        ckpt_dir = payload.get("checkpoint_dir") or CHECKPOINT_DIR
        os.makedirs(ckpt_dir, exist_ok=True)
        raw_lbl = str(payload.get("label") or "auto")
        safe_lbl = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in raw_lbl)[:28] or "auto"
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        cid = f"ckpt_{ts}_{safe_lbl}"
        dst = os.path.join(ckpt_dir, f"{cid}.blend")
        bpy.ops.wm.save_as_mainfile(filepath=dst, copy=True, compress=True)
        return {
            "ok": True,
            "checkpoint_id": cid,
            "filepath": dst,
            "checkpoints_count": len(_list_checkpoints(ckpt_dir)),
        }
    elif action == "list_checkpoints":
        ckpt_dir = payload.get("checkpoint_dir") or CHECKPOINT_DIR
        return {"ok": True, "checkpoints": _list_checkpoints(ckpt_dir)}
    elif action == "rollback_checkpoint":
        ckpt_dir = payload.get("checkpoint_dir") or CHECKPOINT_DIR
        target = payload.get("filepath")
        cid = payload.get("checkpoint_id")
        if not target and cid:
            cand = os.path.join(ckpt_dir, f"{cid}.blend")
            if os.path.isfile(cand):
                target = cand
        if not target:
            ckpts = _list_checkpoints(ckpt_dir)
            if not ckpts:
                return {"ok": False, "error": "No checkpoints available to roll back to"}
            target = ckpts[0]["filepath"]
            cid = ckpts[0]["checkpoint_id"]
        if not os.path.isfile(target):
            return {"ok": False, "error": f"Checkpoint file not found: {target}"}
        bpy.ops.wm.open_mainfile(filepath=target)
        return {"ok": True, "checkpoint_id": cid or os.path.splitext(os.path.basename(target))[0], "rolled_back_to": target}
    elif action == "reload_file":
        src = payload.get("filepath")
        if not src:
            return {"ok": False, "error": "Missing filepath"}
        bpy.ops.wm.open_mainfile(filepath=src)
        return {"ok": True, "loaded": src}
    elif action == "set_shading":
        mode = str(payload.get("shading", "MATERIAL")).upper()
        if mode not in ("WIREFRAME", "SOLID", "MATERIAL", "RENDERED"):
            return {"ok": False, "error": f"Invalid shading mode: {mode}"}
        n = _set_viewport_shading(mode)
        return {"ok": True, "shading": mode, "viewports_updated": n}
    elif action == "set_camera":
        cname = payload.get("camera")
        cam = bpy.data.objects.get(cname) if cname else None
        if not cam or cam.type != 'CAMERA':
            return {"ok": False, "error": f"Camera not found: {cname}"}
        bpy.context.scene.camera = cam
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == 'VIEW_3D':
                    for space in area.spaces:
                        if space.type == 'VIEW_3D' and space.region_3d:
                            space.region_3d.view_perspective = 'CAMERA'
        return {"ok": True, "active_camera": cam.name}
    return {"ok": False, "error": f"Unknown action: {action}"}


def _timer_poll():
    if not _running:
        return None
    while not _cmd_queue.empty():
        conn, payload = _cmd_queue.get_nowait()
        try:
            res = _handle_command(payload)
        except Exception as exc:
            res = {"ok": False, "error": str(exc)}
        try:
            conn.sendall((json.dumps(res, ensure_ascii=False) + "\n").encode("utf-8"))
        finally:
            conn.close()
    return 0.08


def _socket_loop(host, port):
    global _server_socket, _running
    _server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    _server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        _server_socket.bind((host, port))
        _server_socket.listen(4)
        _server_socket.settimeout(0.5)
    except Exception:
        _running = False
        try:
            _server_socket.close()
        except Exception:
            pass
        return
    while _running:
        try:
            conn, _ = _server_socket.accept()
            raw = conn.recv(65536).decode("utf-8").strip()
            payload = json.loads(raw) if raw else {}
            _cmd_queue.put((conn, payload))
        except socket.timeout:
            continue
        except Exception:
            break


if bpy is not None:
    class ARCHREFINE_OT_ToggleBridge(bpy.types.Operator):
        bl_idname = "archrefine.toggle_bridge"
        bl_label = "Toggle ArchRefine Bridge"

        def execute(self, context):
            global _running, _server_thread, _server_socket, _active_port, _active_token, _require_auth
            if _running:
                _running = False
                if _server_socket:
                    try:
                        _server_socket.close()
                    except Exception:
                        pass
                self.report({'INFO'}, f"ArchRefine Bridge stopped (port {_active_port})")
            else:
                port = int(getattr(context.scene, "archrefine_bridge_port", DEFAULT_PORT))
                _require_auth = bool(getattr(context.scene, "archrefine_bridge_require_auth", True))
                _active_token = ensure_auth_token()
                _active_port = port
                _running = True
                _server_thread = threading.Thread(target=_socket_loop, args=("127.0.0.1", port), daemon=True)
                _server_thread.start()
                bpy.app.timers.register(_timer_poll, persistent=True)
                auth_msg = "token auth ON" if _require_auth else "local open mode"
                self.report({'INFO'}, f"ArchRefine Bridge v{BRIDGE_VERSION} listening on 127.0.0.1:{port} ({auth_msg})")
            return {'FINISHED'}


    class ARCHREFINE_OT_RegenToken(bpy.types.Operator):
        bl_idname = "archrefine.regen_token"
        bl_label = "Regenerate Auth Token"

        def execute(self, context):
            global _active_token
            _active_token = ensure_auth_token(force_regenerate=True)
            self.report({'INFO'}, f"New bridge token written to {TOKEN_FILE}")
            return {'FINISHED'}


    class ARCHREFINE_OT_SaveSnapshot(bpy.types.Operator):
        bl_idname = "archrefine.save_snapshot"
        bl_label = "Save Safe Checkpoint"

        def execute(self, context):
            os.makedirs(CHECKPOINT_DIR, exist_ok=True)
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            dst = os.path.join(CHECKPOINT_DIR, f"ckpt_{ts}_manual.blend")
            bpy.ops.wm.save_as_mainfile(filepath=dst, copy=True, compress=True)
            self.report({'INFO'}, f"Checkpoint saved -> {dst}")
            return {'FINISHED'}


    class ARCHREFINE_PT_Panel(bpy.types.Panel):
        bl_label = f"ArchRefine Studio v{BRIDGE_VERSION}"
        bl_idname = "ARCHREFINE_PT_main"
        bl_space_type = 'VIEW_3D'
        bl_region_type = 'UI'
        bl_category = "ArchRefine"

        def draw(self, context):
            layout = self.layout
            box = layout.box()
            status = f"Listening (127.0.0.1:{_active_port})" if _running else "Stopped"
            box.label(text=f"Bridge: {status}", icon='LINKED' if _running else 'UNLINKED')
            box.label(text=f"Last Command: {_last_action}")

            cfg = box.column(align=True)
            cfg.enabled = not _running
            cfg.prop(context.scene, "archrefine_bridge_port", text="Port")
            cfg.prop(context.scene, "archrefine_bridge_require_auth", text="Require Auth Token")

            if getattr(context.scene, "archrefine_bridge_require_auth", True):
                tok = _active_token or (ensure_auth_token() if os.path.isfile(TOKEN_FILE) else "")
                row = box.row(align=True)
                row.label(text=f"Token: {_mask_token(tok)}", icon='LOCKED')
                row.operator("archrefine.regen_token", text="", icon='FILE_REFRESH')

            box.operator(
                "archrefine.toggle_bridge",
                text="Stop Live Bridge" if _running else "Start Live Bridge",
                icon='PAUSE' if _running else 'PLAY',
            )
            col = layout.column(align=True)
            col.operator("archrefine.save_snapshot", text="Save Safe Checkpoint", icon='FILE_TICK')


    classes = (
        ARCHREFINE_OT_ToggleBridge,
        ARCHREFINE_OT_RegenToken,
        ARCHREFINE_OT_SaveSnapshot,
        ARCHREFINE_PT_Panel,
    )


    def register():
        bpy.types.Scene.archrefine_bridge_port = bpy.props.IntProperty(
            name="Bridge Port",
            description="Localhost TCP port (change to avoid port 9876 clashes with other MCP add-ons)",
            default=DEFAULT_PORT,
            min=1024,
            max=65535,
        )
        bpy.types.Scene.archrefine_bridge_require_auth = bpy.props.BoolProperty(
            name="Require Auth Token",
            description="Verify local per-user token (~/.archrefine/bridge_token) on every localhost command",
            default=_require_auth,
        )
        for cls in classes:
            bpy.utils.register_class(cls)


    def unregister():
        global _running
        _running = False
        for cls in reversed(classes):
            bpy.utils.unregister_class(cls)
        if hasattr(bpy.types.Scene, "archrefine_bridge_port"):
            del bpy.types.Scene.archrefine_bridge_port
        if hasattr(bpy.types.Scene, "archrefine_bridge_require_auth"):
            del bpy.types.Scene.archrefine_bridge_require_auth
