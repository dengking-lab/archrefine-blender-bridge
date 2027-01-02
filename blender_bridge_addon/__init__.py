# SPDX-License-Identifier: GPL-3.0-or-later
"""ArchRefine Studio v1.2.0 — Hardened Thin GPL Localhost Bridge Add-on for Blender 4.2+ / 5.3+.

Architecture Note (GPL Process Isolation & Official Blender Lab MCP Co-Pilot):
This add-on stays intentionally thin, transparent, and 100% open-source GPL-3.0-or-later.
It exposes a localhost-only JSON-RPC socket (127.0.0.1, configurable port, default 9876)
secured with a local per-user authentication token (~/.archrefine/bridge_token, chmod 0600)
so ArchRefine Bridge MCP (and Official Blender Lab MCP workflows) can inspect Blender 5.3
GPU/Vulkan/3DGS capabilities, capture lightweight OpenGL/Workbench viewport previews, switch
viewport shading & cameras, save/rollback safe checkpoints, and hot-reload refined .blends
safely on Blender's main UI thread.
"""

import base64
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
    "version": (1, 2, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > ArchRefine",
    "description": "Open-source GPL Co-Pilot localhost bridge with 0600 token auth, viewport preview, Blender 5.3 telemetry & checkpoints",
    "category": "3D View",
}

BRIDGE_VERSION = "1.2.0"
DEFAULT_PORT = int(os.environ.get("ARCHREFINE_BRIDGE_PORT") or os.environ.get("BLENDER_BRIDGE_PORT") or 9876)
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".archrefine")
TOKEN_FILE = os.path.join(CONFIG_DIR, "bridge_token")
CHECKPOINT_DIR = os.path.join(CONFIG_DIR, "checkpoints")
PREVIEW_DIR = os.path.join(CONFIG_DIR, "previews")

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


def _detect_blender_53_capabilities():
    """Inspect Blender 5.3+ runtime telemetry: GPU/Vulkan backend, Cycles denoising/DLSS, and 3DGS/PointCloud budget."""
    ver_tuple = tuple(getattr(bpy.app, "version", (0, 0, 0)))
    is_53_plus = ver_tuple[:2] >= (5, 3)

    # 1. Active GPU viewport backend (VULKAN / OPENGL / METAL)
    gpu_backend = "UNKNOWN"
    try:
        sys_prefs = bpy.context.preferences.system
        gpu_backend = str(getattr(sys_prefs, "gpu_backend", "UNKNOWN") or "UNKNOWN").upper()
    except Exception:
        pass
    if gpu_backend == "UNKNOWN":
        try:
            import gpu
            gpu_backend = str(gpu.platform.backend_type_get() or "UNKNOWN").upper()
        except Exception:
            pass

    # 2. Cycles compute backend + active GPUs + denoiser / DLSS support
    cycles_backend = "CPU"
    active_gpus = []
    try:
        addon = bpy.context.preferences.addons.get("cycles")
        cprefs = addon.preferences if addon else None
        if cprefs is not None:
            cycles_backend = str(getattr(cprefs, "compute_device_type", "NONE") or "NONE")
            active_gpus = [d.name for d in getattr(cprefs, "devices", []) if getattr(d, "use", False) and d.type != 'CPU']
    except Exception:
        pass

    scene = bpy.context.scene
    denoising_enabled = False
    active_denoiser = None
    available_denoisers = []
    dlss_available = False
    try:
        cyc = getattr(scene, "cycles", None)
        if cyc is not None:
            denoising_enabled = bool(getattr(cyc, "use_denoising", False))
            active_denoiser = str(getattr(cyc, "denoiser", "") or "")
            prop = cyc.bl_rna.properties.get("denoiser")
            if prop:
                available_denoisers = [e.identifier for e in prop.enum_items]
            dlss_available = any("DLSS" in d.upper() for d in available_denoisers) or hasattr(cyc, "use_dlss")
    except Exception:
        pass

    # 3. Point Cloud / 3D Gaussian Splatting (3DGS) object & point-budget inspection
    pc_objects = 0
    splat_objects = 0
    total_points = 0
    splat_names = []
    for o in bpy.data.objects:
        otype = getattr(o, "type", "")
        nl = o.name.lower()
        is_pc = otype == 'POINTCLOUD'
        has_splat_attr = False
        pts = 0
        if is_pc and o.data is not None:
            pc_objects += 1
            pts = len(getattr(o.data, "points", []))
            attrs = getattr(o.data, "attributes", None)
            if attrs and any(k in attrs for k in ("f_dc_0", "opacity", "scale_0", "rot_0")):
                has_splat_attr = True
        elif otype == 'MESH' and o.data is not None:
            attrs = getattr(o.data, "attributes", None)
            if attrs and any(k in attrs for k in ("f_dc_0", "opacity", "scale_0")):
                has_splat_attr = True
                pts = len(o.data.vertices)
        if has_splat_attr or (is_pc and any(k in nl for k in ("splat", "3dgs", "gaussian"))):
            splat_objects += 1
            splat_names.append(o.name)
        total_points += pts

    if total_points > 1_000_000:
        pc_budget = "heavy"
    elif total_points > 250_000:
        pc_budget = "high"
    else:
        pc_budget = "ok"

    return {
        "blender_version": bpy.app.version_string,
        "blender_version_tuple": list(ver_tuple),
        "is_blender_5_3_plus": is_53_plus,
        "gpu_backend": gpu_backend,
        "vulkan_active": "VULKAN" in gpu_backend,
        "cycles_backend": cycles_backend,
        "active_gpus": active_gpus,
        "cycles_denoising": {
            "enabled": denoising_enabled,
            "active_denoiser": active_denoiser,
            "available_denoisers": available_denoisers,
            "dlss_available": dlss_available,
        },
        "pointcloud_3dgs": {
            "pointcloud_objects": pc_objects,
            "gaussian_splat_objects": splat_objects,
            "total_points": total_points,
            "budget_status": pc_budget,
            "splat_object_names": splat_names[:10],
        },
    }


def _capture_viewport_preview(payload):
    """Capture a lightweight OpenGL/Workbench viewport preview PNG on Blender's main UI thread."""
    scene = bpy.context.scene
    width = max(128, min(1920, int(payload.get("width", 512))))
    height = max(128, min(1920, int(payload.get("height", 512))))
    return_b64 = bool(payload.get("return_base64", True))
    shading = payload.get("shading")

    dst = payload.get("filepath")
    if not dst:
        os.makedirs(PREVIEW_DIR, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:18]
        dst = os.path.join(PREVIEW_DIR, f"viewport_preview_{ts}.png")
    else:
        dst = os.path.abspath(os.path.expanduser(str(dst)))
        os.makedirs(os.path.dirname(dst), exist_ok=True)

    if shading:
        sm = str(shading).upper()
        if sm in ("WIREFRAME", "SOLID", "MATERIAL", "RENDERED"):
            _set_viewport_shading(sm)

    # Save current render settings
    r = scene.render
    orig_engine = r.engine
    orig_x = r.resolution_x
    orig_y = r.resolution_y
    orig_pct = r.resolution_percentage
    orig_fp = r.filepath
    orig_fmt = r.image_settings.file_format
    orig_cm = r.image_settings.color_mode

    method = "opengl_viewport"
    try:
        r.resolution_x = width
        r.resolution_y = height
        r.resolution_percentage = 100
        r.filepath = dst
        r.image_settings.file_format = 'PNG'
        r.image_settings.color_mode = 'RGBA'

        # Try lightweight OpenGL viewport capture inside active VIEW_3D area first
        captured = False
        try:
            for window in bpy.context.window_manager.windows:
                for area in window.screen.areas:
                    if area.type == 'VIEW_3D':
                        region = next((reg for reg in area.regions if reg.type == 'WINDOW'), None)
                        if region is not None:
                            with bpy.context.temp_override(window=window, area=area, region=region):
                                bpy.ops.render.opengl(write_still=True)
                            captured = os.path.isfile(dst)
                            break
                if captured:
                    break
        except Exception:
            captured = False

        # Fallback: fast BLENDER_WORKBENCH render (works headless or when no VIEW_3D is open!)
        if not captured:
            method = "workbench_fallback"
            r.engine = 'BLENDER_WORKBENCH'
            if scene.camera is None:
                cams = [o for o in bpy.data.objects if o.type == 'CAMERA']
                if cams:
                    scene.camera = cams[0]
            bpy.ops.render.render(write_still=True)
    finally:
        r.engine = orig_engine
        r.resolution_x = orig_x
        r.resolution_y = orig_y
        r.resolution_percentage = orig_pct
        r.filepath = orig_fp
        r.image_settings.file_format = orig_fmt
        r.image_settings.color_mode = orig_cm

    if not os.path.isfile(dst):
        return {"ok": False, "error": f"Viewport preview render did not write output file: {dst}"}

    size_bytes = os.path.getsize(dst)
    out = {
        "ok": True,
        "filepath": dst,
        "width": width,
        "height": height,
        "size_bytes": size_bytes,
        "method": method,
        "note": (
            "Lightweight OpenGL/Workbench viewport preview captured for rapid multimodal feedback. "
            "For deterministic 2x2 Quad-View diagnostic sheets and Auto-GPU Cycles renders, see ArchRefine Studio Pro (https://archrefine.com)."
        ),
    }
    if return_b64 and size_bytes <= 4 * 1024 * 1024:
        with open(dst, "rb") as f:
            out["base64"] = base64.b64encode(f.read()).decode("ascii")
    return out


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
        caps = _detect_blender_53_capabilities()
        return {
            "ok": True,
            "bridge_version": BRIDGE_VERSION,
            "port": _active_port,
            "auth_enabled": _require_auth,
            "blender_version": bpy.app.version_string,
            "gpu_backend": caps["gpu_backend"],
            "vulkan_active": caps["vulkan_active"],
            "capabilities_53": caps,
            "filepath": bpy.data.filepath,
            "objects": len(bpy.data.objects),
            "materials": len(bpy.data.materials),
            "packed_images": sum(1 for img in bpy.data.images if img.packed_file),
        }
    elif action == "scene_summary":
        caps = _detect_blender_53_capabilities()
        return {
            "ok": True,
            "filepath": bpy.data.filepath,
            "render_engine": bpy.context.scene.render.engine,
            "collections": [{"name": c.name, "objects": len(c.objects)} for c in bpy.data.collections],
            "cameras": [o.name for o in bpy.data.objects if o.type == 'CAMERA'],
            "active_camera": bpy.context.scene.camera.name if bpy.context.scene.camera else None,
            "gpu_backend": caps["gpu_backend"],
            "vulkan_active": caps["vulkan_active"],
            "pointcloud_3dgs": caps["pointcloud_3dgs"],
            "capabilities_53": caps,
        }
    elif action == "viewport_preview":
        return _capture_viewport_preview(payload)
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
