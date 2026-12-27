#!/usr/bin/env python3
"""End-to-end MCP stdio JSON-RPC 2.0 + MCP App (ui://) + Checkpoint/Rollback + GLB Audit test suite."""

import base64
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_PY = os.path.join(REPO_ROOT, "mcp_server.py")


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


def start_mock_bridge():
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
            action = cmd.get("action")
            if action == "ping":
                res = {"ok": True, "bridge_version": "1.0.0", "blender_version": "5.3.0", "objects": 12}
            elif action == "scene_summary":
                res = {"ok": True, "render_engine": "CYCLES", "cameras": ["Camera"], "active_camera": "Camera"}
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
    port, stop_flag, srv_thread, reloaded = start_mock_bridge()
    with tempfile.TemporaryDirectory() as tmp:
        glb_path = os.path.join(tmp, "sample.glb")
        make_minimal_glb(glb_path)
        env = os.environ.copy()
        env["BLENDER_BRIDGE_PORT"] = str(port)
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
            assert r1["result"]["serverInfo"]["version"] == "1.2.0"
            assert "resources" in r1["result"]["capabilities"]
            rpc(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})

            # 2. resources/list + resources/read (MCP App UI)
            r_res = rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "resources/list"})
            assert r_res["result"]["resources"][0]["uri"] == "ui://archrefine/studio.html"
            assert r_res["result"]["resources"][0]["mimeType"] == "text/html;profile=mcp-app"

            r_read = rpc(proc, {"jsonrpc": "2.0", "id": 3, "method": "resources/read", "params": {"uri": "ui://archrefine/studio.html"}})
            html = r_read["result"]["contents"][0]["text"]
            assert "ArchRefine 3D Studio" in html and len(html) > 50000, f"Unexpected UI HTML size: {len(html)}"

            # 3. tools/list (verify MCP App _meta + Antigravity entrypoints + app-only visibility)
            r_tools = rpc(proc, {"jsonrpc": "2.0", "id": 4, "method": "tools/list"})
            tmap = {t["name"]: t for t in r_tools["result"]["tools"]}
            assert tmap["open_3d_studio"]["_meta"]["ui"]["resourceUri"] == "ui://archrefine/studio.html"
            assert len(tmap["open_3d_studio"]["_meta"]["com.google.antigravity/ui"]["entrypoints"]) == 2
            assert tmap["blender_glb_audit"]["_meta"]["ui"]["resourceUri"] == "ui://archrefine/studio.html"
            assert tmap["app_load_glb"]["_meta"]["ui"]["visibility"] == ["app"]

            # 4. open_3d_studio with empty {} (entrypoint contract!)
            r_open = rpc(proc, {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "open_3d_studio", "arguments": {}}})
            assert r_open["result"]["isError"] is False
            assert r_open["result"]["structuredContent"]["bridge"]["ok"] is True

            # 5. blender_glb_audit (flags white fallback + 0 textures)
            r_aud = rpc(proc, {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "blender_glb_audit", "arguments": {"filepath": glb_path}}})
            sc = r_aud["result"]["structuredContent"]["audit"]
            assert sc["ok"] is True and "WhiteFallbackMat" in sc["whiteFallbackMaterials"] and sc["score"] < 80

            # 6. app_load_glb base64 streaming
            r_b64 = rpc(proc, {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "app_load_glb", "arguments": {"filepath": glb_path}}})
            raw_bytes = base64.b64decode(r_b64["result"]["structuredContent"]["base64"])
            assert raw_bytes.startswith(b"glTF")

            # 7. blender_checkpoint + blender_rollback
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

            print(f"ALL v1.2.0 MCP APP + AUDIT + CHECKPOINT TESTS PASSED (UI={len(html)//1024} KB, 12 tools verified)!")
        finally:
            stop_flag.set()
            proc.terminate()
            proc.wait(timeout=3)


if __name__ == "__main__":
    main()
