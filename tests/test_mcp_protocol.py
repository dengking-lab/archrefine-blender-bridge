#!/usr/bin/env python3
"""End-to-end MCP stdio JSON-RPC 2.0 protocol verification for mcp_server.py."""

import json
import os
import socket
import subprocess
import sys
import threading

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_PY = os.path.join(REPO_ROOT, "mcp_server.py")


def start_mock_bridge():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    port = srv.getsockname()[1]
    srv.listen(4)
    stop_flag = threading.Event()

    def loop():
        srv.settimeout(0.2)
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
            else:
                res = {"ok": True, "echo": cmd}
            conn.sendall((json.dumps(res) + "\n").encode("utf-8"))
            conn.close()
        srv.close()

    t = threading.Thread(target=loop, daemon=True)
    t.start()
    return port, stop_flag, t


def rpc(proc, payload):
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()
    if "id" not in payload:
        return None
    line = proc.stdout.readline()
    assert line, "Expected JSON-RPC response line"
    return json.loads(line)


def main():
    port, stop_flag, srv_thread = start_mock_bridge()
    env = os.environ.copy()
    env["BLENDER_BRIDGE_PORT"] = str(port)
    proc = subprocess.Popen(
        [sys.executable, SERVER_PY],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        # 1. initialize
        r1 = rpc(proc, {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "1.0"}},
        })
        assert r1["result"]["serverInfo"]["name"] == "archrefine-blender-mcp"
        assert r1["result"]["serverInfo"]["version"] == "1.1.0"

        # 2. notifications/initialized (no response expected)
        rpc(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})

        # 3. ping
        r2 = rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "ping"})
        assert r2["result"] == {}

        # 4. tools/list
        r3 = rpc(proc, {"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        names = [t["name"] for t in r3["result"]["tools"]]
        assert names == [
            "blender_ping",
            "blender_scene_summary",
            "blender_set_shading",
            "blender_set_camera",
            "blender_save_snapshot",
            "blender_reload_file",
        ], f"Unexpected tools: {names}"

        # 5. tools/call (live mock bridge)
        r4 = rpc(proc, {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "blender_ping", "arguments": {}}})
        assert r4["result"]["isError"] is False
        ping_data = json.loads(r4["result"]["content"][0]["text"])
        assert ping_data["ok"] is True and ping_data["blender_version"] == "5.3.0"

        r5 = rpc(proc, {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "blender_set_shading", "arguments": {"shading": "RENDERED"}}})
        assert r5["result"]["isError"] is False
        assert json.loads(r5["result"]["content"][0]["text"])["shading"] == "RENDERED"

        # 6. tools/call graceful error when Blender bridge is offline
        stop_flag.set()
        srv_thread.join(timeout=1.0)
        r6 = rpc(proc, {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "blender_scene_summary", "arguments": {}}})
        assert r6["result"]["isError"] is True
        assert "Could not connect to Blender Bridge" in r6["result"]["content"][0]["text"]

        print(f"ALL MCP PROTOCOL TESTS PASSED (6 tools verified, mock bridge + offline fallback OK)!")
    finally:
        stop_flag.set()
        proc.terminate()
        proc.wait(timeout=3)


if __name__ == "__main__":
    main()
