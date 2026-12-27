#!/usr/bin/env python3
"""Minimal zero-dependency TCP test client for ArchRefine Blender Bridge (127.0.0.1:9876).

Usage:
  1. Enable the add-on in Blender 4.2+ / 5.x and click "Start Live Bridge" in View3D > N > ArchRefine.
  2. Run: python3 examples/test_bridge.py
"""

import json
import socket
import sys

HOST = "127.0.0.1"
PORT = 9876


def send_cmd(payload: dict, timeout: float = 5.0) -> dict:
    with socket.create_connection((HOST, PORT), timeout=timeout) as sock:
        sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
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
        print("-> ping")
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
