#!/usr/bin/env python3
"""End-to-end MCP stdio JSON-RPC 2.0 + MCP App (ui://) + Bridge v1.2 Token Auth + Viewport Preview + Blender 5.3 Telemetry + GLB Dispersion/Post-AI Audit + TDQS Annotations test suite."""

import base64
import hmac
import importlib.util
import json
import os
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_PY = os.path.join(REPO_ROOT, "mcp_server.py")
BRIDGE_PY = os.path.join(REPO_ROOT, "blender_bridge_addon", "__init__.py")


def make_minimal_glb(path: str) -> None:
    """Create a valid minimal binary glTF 2.0 (.glb) with 1 untextured bright-white material."""
    gltf = {
        "asset": {"version": "2.0", "generator": "archrefine-test"},
        "meshes": [{"name": "Cube", "primitives": [{"attributes": {"POSITION": 0}}]}],
        "accessors": [{"componentType": 5126, "count": 36, "type": "VEC3"}],
        "materials": [{"name": "WhiteFallbackMat", "pbrMetallicRoughness": {"baseColorFactor": [0.95, 0.95, 0.95, 1.0]}}],
    }
    raw_json = json.dumps(gltf).encode("utf-8")
    pad = (4 - (len(raw_json) % 4)) % 4
    raw_json += b" " * pad
    total_len = 12 + 8 + len(raw_json)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total_len))
        f.write(struct.pack("<II", len(raw_json), 0x4E4F534A))
        f.write(raw_json)


def make_dispersion_ai_soup_glb(path: str) -> None:
    """Create a synthetic GLB testing Blender 5.3 KHR_materials_dispersion/transmission + >80k Post-AI triangle soup + duplicate mats."""
    gltf = {
        "asset": {"version": "2.0", "generator": "Blender 5.3.1"},
        "extensionsUsed": ["KHR_materials_dispersion", "KHR_materials_transmission"],
        "meshes": [{"name": "AISoupMesh", "primitives": [{"attributes": {"POSITION": 0}}]}],
        "accessors": [{"componentType": 5126, "count": 270000, "type": "VEC3"}],  # 90,000 triangles (>80k threshold)
        "materials": [
            {
                "name": "GemDispersionGlass",
                "pbrMetallicRoughness": {"baseColorFactor": [0.95, 0.98, 1.0, 1.0], "metallicFactor": 0.0, "roughnessFactor": 0.05},
                "extensions": {
                    "KHR_materials_dispersion": {"dispersion": 0.12},
                    "KHR_materials_transmission": {"transmissionFactor": 0.95},
                },
            },
            {"name": "PlasticA", "pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.5, 0.5, 1.0], "metallicFactor": 0.0, "roughnessFactor": 0.5}},
            {"name": "PlasticB_Dup", "pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.5, 0.5, 1.0], "metallicFactor": 0.0, "roughnessFactor": 0.5}},
        ],
    }
    raw_json = json.dumps(gltf).encode("utf-8")
    pad = (4 - (len(raw_json) % 4)) % 4
    raw_json += b" " * pad
    total_len = 12 + 8 + len(raw_json)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total_len))
        f.write(struct.pack("<II", len(raw_json), 0x4E4F534A))
        f.write(raw_json)


def test_bridge_addon_auth_helpers() -> None:
    """Verify Bridge v1.2.0 local 0600 token generation and constant-time payload verification."""
    spec = importlib.util.spec_from_file_location("archrefine_bridge_mod", BRIDGE_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.BRIDGE_VERSION == "1.2.0"
    with tempfile.TemporaryDirectory() as td:
        tok_path = os.path.join(td, "bridge_token")
        t1 = mod.ensure_auth_token(tok_path)
        assert len(t1) == 32
        if os.name == "posix":
            assert stat.S_IMODE(os.stat(tok_path).st_mode) == 0o600
        assert mod.ensure_auth_token(tok_path) == t1
        assert not mod.verify_payload_auth({"action": "ping"}, t1, True)
        assert not mod.verify_payload_auth({"action": "ping", "token": "badtoken"}, t1, True)
        assert mod.verify_payload_auth({"action": "ping", "token": t1}, t1, True)
        assert mod.verify_payload_auth({"action": "ping"}, t1, False)
        t2 = mod.ensure_auth_token(tok_path, force_regenerate=True)
        assert t2 != t1 and len(t2) == 32


def start_mock_bridge(expected_token: str):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    port = srv.getsockname()[1]
    srv.listen(4)
    stop_flag = threading.Event()
    reloaded = []

    def loop():
        srv.settimeout(0.15)
        while not stop_flag.is_set():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            raw = conn.recv(65536).decode("utf-8").strip()
            cmd = json.loads(raw)
            provided = str(cmd.get("token") or "")
            if not hmac.compare_digest(provided, expected_token):
                res = {"ok": False, "error": "Unauthorized: invalid or missing bridge token."}
                conn.sendall((json.dumps(res) + "\n").encode("utf-8"))
                conn.close()
                continue
            action = cmd.get("action")
            if action == "ping":
                res = {
                    "ok": True,
                    "bridge_version": "1.2.0",
                    "auth_enabled": True,
                    "blender_version": "5.3.1",
                    "gpu_backend": "VULKAN",
                    "vulkan_active": True,
                    "capabilities_53": {
                        "is_blender_5_3_plus": True,
                        "gpu_backend": "VULKAN",
                        "vulkan_active": True,
                        "cycles_denoising": {"enabled": True, "active_denoiser": "OPENIMAGEDENOISE", "dlss_available": False},
                        "pointcloud_3dgs": {"pointcloud_objects": 1, "gaussian_splat_objects": 1, "total_points": 42000, "budget_status": "ok"},
                    },
                    "objects": 12,
                }
            elif action == "scene_summary":
                res = {
                    "ok": True,
                    "render_engine": "CYCLES",
                    "cameras": ["Camera"],
                    "active_camera": "Camera",
                    "gpu_backend": "VULKAN",
                    "vulkan_active": True,
                    "pointcloud_3dgs": {"pointcloud_objects": 1, "gaussian_splat_objects": 1, "total_points": 42000, "budget_status": "ok"},
                }
            elif action == "viewport_preview":
                # Minimal 1x1 PNG bytes for mock preview verification
                tiny_png_b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
                res = {
                    "ok": True,
                    "filepath": "/tmp/mock_viewport_preview.png",
                    "width": cmd.get("width", 512),
                    "height": cmd.get("height", 512),
                    "size_bytes": 68,
                    "method": "opengl_viewport",
                    "base64": tiny_png_b64,
                    "note": "Lightweight OpenGL/Workbench viewport preview. For 2x2 Quad-View & Auto-GPU Cycles, see ArchRefine Studio Pro.",
                }
            elif action == "set_shading":
                res = {"ok": True, "shading": cmd["shading"], "viewports_updated": 1}
            elif action == "save_copy":
                with open(cmd["filepath"], "wb") as f:
                    f.write(b"BLENDER-MOCK-SNAPSHOT")
                res = {"ok": True, "saved_copy": cmd["filepath"]}
            elif action == "reload_file":
                reloaded.append(cmd["filepath"])
                res = {"ok": True, "loaded": cmd["filepath"]}
            else:
                res = {"ok": True, "echo": cmd}
            conn.sendall((json.dumps(res) + "\n").encode("utf-8"))
            conn.close()
        srv.close()

    t = threading.Thread(target=loop, daemon=True)
    t.start()
    return port, stop_flag, t, reloaded


def rpc(proc, payload):
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()
    if "id" not in payload:
        return None
    line = proc.stdout.readline()
    assert line, "Expected JSON-RPC response line"
    return json.loads(line)


def main():
    test_bridge_addon_auth_helpers()
    expected_token = "a1b2c3d4e5f60718293a4b5c6d7e8f90"
    port, stop_flag, srv_thread, reloaded = start_mock_bridge(expected_token)
    with tempfile.TemporaryDirectory() as tmp:
        glb_path = os.path.join(tmp, "sample.glb")
        make_minimal_glb(glb_path)
        disp_glb_path = os.path.join(tmp, "dispersion_soup.glb")
        make_dispersion_ai_soup_glb(disp_glb_path)
        tok_file = os.path.join(tmp, "bridge_token")
        with open(tok_file, "w", encoding="utf-8") as f:
            f.write(expected_token + "\n")

        env = os.environ.copy()
        env.pop("ARCHREFINE_BRIDGE_TOKEN", None)
        env.pop("BLENDER_BRIDGE_TOKEN", None)
        env["ARCHREFINE_BRIDGE_PORT"] = str(port)
        env["ARCHREFINE_BRIDGE_TOKEN_FILE"] = tok_file
        env["ARCHREFINE_CHECKPOINT_DIR"] = os.path.join(tmp, "checkpoints")

        proc = subprocess.Popen(
            [sys.executable, SERVER_PY],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        try:
            # 1. initialize (must advertise both tools & resources for MCP Apps!)
            r1 = rpc(proc, {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "1.0"}},
            })
            assert r1["result"]["serverInfo"]["version"] == "1.4.0"
            assert "resources" in r1["result"]["capabilities"]
            rpc(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})

            # 2. resources/list + resources/read (MCP App UI)
            r_res = rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "resources/list"})
            assert r_res["result"]["resources"][0]["uri"] == "ui://archrefine/studio.html"
            assert r_res["result"]["resources"][0]["mimeType"] == "text/html;profile=mcp-app"

            r_read = rpc(proc, {"jsonrpc": "2.0", "id": 3, "method": "resources/read", "params": {"uri": "ui://archrefine/studio.html"}})
            html = r_read["result"]["contents"][0]["text"]
            assert "ArchRefine 3D Studio" in html and "v1.3.0" in html and len(html) > 50000

            # 3. tools/list (verify MCP App _meta + Antigravity entrypoints + app-only visibility + full Glama TDQS annotations)
            r_tools = rpc(proc, {"jsonrpc": "2.0", "id": 4, "method": "tools/list"})
            tools_list = r_tools["result"]["tools"]
            tmap = {t["name"]: t for t in tools_list}
            assert len(tools_list) == 13, f"Expected 13 tools (11 model + 2 app), got {len(tools_list)}"
            assert "blender_viewport_preview" in tmap
            for t in tools_list:
                ann = t.get("annotations") or {}
                for k in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"):
                    assert k in ann, f"Tool {t['name']} missing TDQS annotation '{k}'"
            assert tmap["open_3d_studio"]["_meta"]["ui"]["resourceUri"] == "ui://archrefine/studio.html"
            assert len(tmap["open_3d_studio"]["_meta"]["com.google.antigravity/ui"]["entrypoints"]) == 2
            assert tmap["blender_glb_audit"]["_meta"]["ui"]["resourceUri"] == "ui://archrefine/studio.html"
            assert tmap["app_load_glb"]["_meta"]["ui"]["visibility"] == ["app"]

            # 4. open_3d_studio with empty {} — verifies token-authenticated ping + Blender 5.3 telemetry!
            r_open = rpc(proc, {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "open_3d_studio", "arguments": {}}})
            assert r_open["result"]["isError"] is False
            assert r_open["result"]["structuredContent"]["bridge"]["ok"] is True
            assert r_open["result"]["structuredContent"]["bridge"]["bridge_version"] == "1.2.0"
            assert r_open["result"]["structuredContent"]["bridge"]["vulkan_active"] is True

            # 5. blender_glb_audit (flags white fallback + 0 textures)
            r_aud = rpc(proc, {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "blender_glb_audit", "arguments": {"filepath": glb_path}}})
            sc = r_aud["result"]["structuredContent"]["audit"]
            assert sc["ok"] is True and "WhiteFallbackMat" in sc["whiteFallbackMaterials"] and sc["score"] < 80

            # 5b. blender_glb_audit on Blender 5.3 Dispersion + Post-AI 3D >80k triangle soup GLB
            r_disp = rpc(proc, {"jsonrpc": "2.0", "id": 61, "method": "tools/call", "params": {"name": "blender_glb_audit", "arguments": {"filepath": disp_glb_path}}})
            dsc = r_disp["result"]["structuredContent"]["audit"]
            assert dsc["ok"] is True
            assert dsc["blender53Extensions"]["hasDispersion"] is True
            assert dsc["blender53Extensions"]["hasTransmission"] is True
            assert "GemDispersionGlass" in dsc["blender53Extensions"]["dispersionMaterials"]
            assert dsc["postAi3dHealth"]["isTriangleSoup"] is True
            assert dsc["postAi3dHealth"]["duplicateMaterialSlots"] == 1

            # 5c. blender_viewport_preview (inline PNG image content block + Studio Pro note)
            r_vp = rpc(proc, {"jsonrpc": "2.0", "id": 62, "method": "tools/call", "params": {"name": "blender_viewport_preview", "arguments": {"width": 512, "height": 512}}})
            assert r_vp["result"]["isError"] is False
            img_blocks = [b for b in r_vp["result"]["content"] if b.get("type") == "image"]
            assert len(img_blocks) == 1 and img_blocks[0]["mimeType"] == "image/png"
            assert "ArchRefine Studio Pro" in r_vp["result"]["structuredContent"]["note"]

            # 6. app_load_glb base64 streaming
            r_b64 = rpc(proc, {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "app_load_glb", "arguments": {"filepath": glb_path}}})
            raw_bytes = base64.b64decode(r_b64["result"]["structuredContent"]["base64"])
            assert raw_bytes.startswith(b"glTF")

            # 7. blender_checkpoint + blender_rollback (over token-secured mock bridge)
            r_cp = rpc(proc, {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "blender_checkpoint", "arguments": {"label": "before_bevel"}}})
            cp_id = r_cp["result"]["structuredContent"]["checkpoint"]["id"]
            assert os.path.isfile(r_cp["result"]["structuredContent"]["checkpoint"]["filepath"])

            r_rb = rpc(proc, {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "blender_rollback", "arguments": {"checkpoint_id": cp_id}}})
            assert r_rb["result"]["structuredContent"]["ok"] is True and len(reloaded) == 1

            # 8. offline graceful fallback
            stop_flag.set()
            srv_thread.join(timeout=1.0)
            r_off = rpc(proc, {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "blender_scene_summary", "arguments": {}}})
            assert r_off["result"]["isError"] is True

            print(f"ALL v1.4.0 MCP APP + BRIDGE v1.2 TOKEN AUTH + VIEWPORT PREVIEW + BLENDER 5.3 TELEMETRY + DISPERSION/POST-AI AUDIT + TDQS TESTS PASSED (UI={len(html)//1024} KB, {len(tools_list)} tools verified)!")
        finally:
            stop_flag.set()
            proc.terminate()
            proc.wait(timeout=3)


if __name__ == "__main__":
    main()
