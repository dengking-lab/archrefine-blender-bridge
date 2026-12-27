# SPDX-License-Identifier: GPL-3.0-or-later
"""ArchRefine Studio v1.0.0 — Thin GPL Localhost Bridge Add-on for Blender 4.2+ / 5.x.

Architecture Note (GPL Process Isolation):
This add-on stays intentionally thin, transparent, and 100% open-source GPL-3.0-or-later.
It exposes a localhost-only JSON-RPC socket (127.0.0.1:9876) that allows ArchRefine Studio
MCP (running outside Blender's process space) to inspect active scene metadata, switch
viewport shading & active cameras, save safe working copies, and hot-reload refined .blends
safely on Blender's main UI thread via bpy.app.timers.
"""

import bpy
import json
import queue
import socket
import threading

bl_info = {
    "name": "ArchRefine Studio — Local Bridge",
    "author": "ArchRefine Studio",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > ArchRefine",
    "description": "Open-source GPL localhost bridge connecting Blender 4.2+/5.x to ArchRefine Studio MCP",
    "category": "3D View",
}

_server_socket = None
_server_thread = None
_running = False
_cmd_queue = queue.Queue()
_last_action = "Idle"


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
    action = payload.get("action")
    _last_action = str(action or "unknown")
    if action == "ping":
        return {
            "ok": True,
            "bridge_version": "1.0.0",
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
        bpy.ops.wm.save_as_mainfile(filepath=dst, copy=True, compress=True)
        return {"ok": True, "saved_copy": dst}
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
    _server_socket.bind((host, port))
    _server_socket.listen(4)
    _server_socket.settimeout(0.5)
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


class ARCHREFINE_OT_ToggleBridge(bpy.types.Operator):
    bl_idname = "archrefine.toggle_bridge"
    bl_label = "Toggle ArchRefine Bridge"

    def execute(self, context):
        global _running, _server_thread, _server_socket
        if _running:
            _running = False
            if _server_socket:
                try:
                    _server_socket.close()
                except Exception:
                    pass
            self.report({'INFO'}, "ArchRefine Bridge stopped")
        else:
            _running = True
            _server_thread = threading.Thread(target=_socket_loop, args=("127.0.0.1", 9876), daemon=True)
            _server_thread.start()
            bpy.app.timers.register(_timer_poll, persistent=True)
            self.report({'INFO'}, "ArchRefine Bridge v1.0.0 listening on 127.0.0.1:9876")
        return {'FINISHED'}


class ARCHREFINE_OT_SaveSnapshot(bpy.types.Operator):
    bl_idname = "archrefine.save_snapshot"
    bl_label = "Save Working Snapshot"

    def execute(self, context):
        if not bpy.data.filepath:
            self.report({'WARNING'}, "Save your .blend file once before creating a snapshot")
            return {'CANCELLED'}
        dst = bpy.data.filepath.replace(".blend", "_snapshot.blend")
        bpy.ops.wm.save_as_mainfile(filepath=dst, copy=True, compress=True)
        self.report({'INFO'}, f"Snapshot saved -> {dst}")
        return {'FINISHED'}


class ARCHREFINE_PT_Panel(bpy.types.Panel):
    bl_label = "ArchRefine Studio v1.0"
    bl_idname = "ARCHREFINE_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "ArchRefine"

    def draw(self, context):
        layout = self.layout
        box = layout.box()
        status = "Connected (127.0.0.1:9876)" if _running else "Stopped"
        box.label(text=f"Bridge: {status}", icon='LINKED' if _running else 'UNLINKED')
        box.label(text=f"Last Command: {_last_action}")
        box.operator(
            "archrefine.toggle_bridge",
            text="Stop Live Bridge" if _running else "Start Live Bridge",
            icon='PAUSE' if _running else 'PLAY',
        )
        col = layout.column(align=True)
        col.operator("archrefine.save_snapshot", text="Save Safe Snapshot", icon='FILE_TICK')


classes = (ARCHREFINE_OT_ToggleBridge, ARCHREFINE_OT_SaveSnapshot, ARCHREFINE_PT_Panel)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    global _running
    _running = False
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
