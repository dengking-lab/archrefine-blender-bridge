#!/usr/bin/env python3
"""Minimal zero-dependency TCP test client for ArchRefine Blender Bridge v1.1.0.

Usage:
  1. Enable the add-on in Blender 4.2+ / 5.x and click "Start Live Bridge" in View3D > N > ArchRefine.
  2. Run: python3 examples/test_bridge.py
  (Automatically reads ~/.archrefine/bridge_token and honors ARCHREFINE_BRIDGE_PORT / BLENDER_BRIDGE_PORT.)
"""

import json
import os
import socket
import sys

HOST = os.environ.get("BLENDER_BRIDGE_HOST", "127.0.0.1")
PORT = int(os.environ.get("ARCHREFINE_BRIDGE_PORT") or os.environ.get("BLENDER_BRIDGE_PORT") or "9876")
TOKEN_FILE = os.environ.get("ARCHREFINE_BRIDGE_TOKEN_FILE", os.path.expanduser("~/.archrefine/bridge_token"))


def _read_token() -> str:
    env_tok = (os.environ.get("ARCHREFINE_BRIDGE_TOKEN") or os.environ.get("BLENDER_BRIDGE_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    if os.path.isfile(TOKEN_FILE):
        with open(TOKEN_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    return ""


def send_cmd(payload: dict, timeout: float = 5.0) -> dict:
    wire = dict(payload)
    tok = _read_token()
    if tok:
        wire["token"] = tok
    with socket.create_connection((HOST, PORT), timeout=timeout) as sock:
        sock.sendall((json.dumps(wire) + "\n").encode("utf-8"))
        chunks = []
        while True:
            data = sock.recv(65536)
            if not data:
                break
            chunks.append(data)
            if b"\n" in data:
                break
    return json.loads(b"".join(chunks).decode("utf-8").strip())


def main() -> int:
    try:
        print(f"-> ping ({HOST}:{PORT})")
        print(json.dumps(send_cmd({"action": "ping"}), indent=2, ensure_ascii=False))
        print("\n-> scene_summary")
        print(json.dumps(send_cmd({"action": "scene_summary"}), indent=2, ensure_ascii=False))
        return 0
    except OSError as exc:
        print(f"Could not connect to {HOST}:{PORT} ({exc}).", file=sys.stderr)
        print("Make sure Blender is open and 'Start Live Bridge' is active in View3D > N > ArchRefine.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
