#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""ArchRefine Blender MCP Server v1.1.0 (Open-Source Community Edition).

Zero-dependency Python Model Context Protocol (MCP) stdio server that connects
AI coding agents (Claude Desktop, Claude Code, Cursor, Antigravity, Windsurf,
and any MCP client) to a running Blender 4.2+ / 5.x session via the included
GPL-3.0 localhost TCP bridge add-on (default 127.0.0.1:9876).

Environment variables:
  BLENDER_BRIDGE_HOST  Localhost bridge host (default: 127.0.0.1)
  BLENDER_BRIDGE_PORT  Localhost bridge TCP port (default: 9876)
  BLENDER_BRIDGE_TIMEOUT  Socket timeout in seconds (default: 10.0)
"""

from __future__ import annotations

import json
import os
import socket
import sys
from typing import Any, Dict, List, Optional

SERVER_NAME = "archrefine-blender-mcp"
SERVER_VERSION = "1.1.0"
PROTOCOL_VERSION = "2024-11-05"

DEFAULT_HOST = os.environ.get("BLENDER_BRIDGE_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("BLENDER_BRIDGE_PORT", "9876"))
DEFAULT_TIMEOUT = float(os.environ.get("BLENDER_BRIDGE_TIMEOUT", "10.0"))


TOOLS: List[Dict[str, Any]] = [
    {
        "name": "blender_ping",
        "description": (
            "Ping the live Blender 4.2+/5.x bridge (127.0.0.1:9876) and return "
            "bridge version, Blender version, active .blend filepath, and object, "
            "material, and packed-texture counts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Ping Live Blender Bridge",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "blender_scene_summary",
        "description": (
            "Inspect the active Blender scene: returns active filepath, render engine "
            "(CYCLES/BLENDER_EEVEE_NEXT), collection hierarchy with object counts, "
            "all camera names, and the active scene camera."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Summarize Active Blender Scene",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "blender_set_shading",
        "description": (
            "Switch shading mode across all open 3D Viewports in the running Blender session."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "shading": {
                    "type": "string",
                    "enum": ["WIREFRAME", "SOLID", "MATERIAL", "RENDERED"],
                    "description": "Target Blender 3D Viewport shading mode.",
                    "default": "MATERIAL",
                }
            },
            "required": ["shading"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Set 3D Viewport Shading Mode",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "blender_set_camera",
        "description": (
            "Set a named Blender camera object as the active scene camera and switch "
            "all 3D Viewports into camera perspective."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "camera": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Exact name of a CAMERA object in the active Blender scene.",
                }
            },
            "required": ["camera"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Focus Active Blender Camera",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "blender_save_snapshot",
        "description": (
            "Save a compressed, non-destructive .blend copy of the active Blender scene "
            "to the specified filepath without altering the currently open file path."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Absolute destination path ending in .blend (e.g. /tmp/scene_snapshot.blend).",
                }
            },
            "required": ["filepath"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Save Non-Destructive .blend Snapshot",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": False,
        },
    },
    {
        "name": "blender_reload_file",
        "description": (
            "Hot-reload a .blend file into the active Blender viewport session on the "
            "main UI thread (useful after external headless refinement or baking)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Absolute path to the .blend file to open in the live viewport.",
                }
            },
            "required": ["filepath"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Reload .blend File in Live Viewport",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
]


def query_blender_bridge(
    payload: Dict[str, Any],
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    timeout: float = DEFAULT_TIMEOUT,
) -> Dict[str, Any]:
    """Send a single newline-delimited JSON command to the Blender localhost TCP bridge."""
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
        chunks: List[bytes] = []
        while True:
            data = sock.recv(65536)
            if not data:
                break
            chunks.append(data)
            if b"\n" in data:
                break
    raw = b"".join(chunks).decode("utf-8").strip()
    if not raw:
        return {"ok": False, "error": "Empty response from Blender bridge."}
    return json.loads(raw)


def execute_tool(name: str, arguments: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    args = arguments or {}
    if name == "blender_ping":
        bridge_payload: Dict[str, Any] = {"action": "ping"}
    elif name == "blender_scene_summary":
        bridge_payload = {"action": "scene_summary"}
    elif name == "blender_set_shading":
        shading = str(args.get("shading", "MATERIAL")).upper()
        if shading not in ("WIREFRAME", "SOLID", "MATERIAL", "RENDERED"):
            return {
                "content": [{"type": "text", "text": f"Invalid shading mode: {shading}"}],
                "isError": True,
            }
        bridge_payload = {"action": "set_shading", "shading": shading}
    elif name == "blender_set_camera":
        camera = str(args.get("camera", "")).strip()
        if not camera:
            return {
                "content": [{"type": "text", "text": "Missing required argument: camera"}],
                "isError": True,
            }
        bridge_payload = {"action": "set_camera", "camera": camera}
    elif name == "blender_save_snapshot":
        filepath = str(args.get("filepath", "")).strip()
        if not filepath:
            return {
                "content": [{"type": "text", "text": "Missing required argument: filepath"}],
                "isError": True,
            }
        bridge_payload = {"action": "save_copy", "filepath": filepath}
    elif name == "blender_reload_file":
        filepath = str(args.get("filepath", "")).strip()
        if not filepath:
            return {
                "content": [{"type": "text", "text": "Missing required argument: filepath"}],
                "isError": True,
            }
        bridge_payload = {"action": "reload_file", "filepath": filepath}
    else:
        return {
            "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
            "isError": True,
        }

    try:
        res = query_blender_bridge(bridge_payload)
    except OSError as exc:
        msg = (
            f"Could not connect to Blender Bridge at {DEFAULT_HOST}:{DEFAULT_PORT} ({exc}). "
            "Open Blender 4.2+/5.x, install archrefine_bridge-1.0.0.zip, and click "
            "'Start Live Bridge' in View3D > N > ArchRefine."
        )
        return {"content": [{"type": "text", "text": msg}], "isError": True}
    except Exception as exc:
        return {"content": [{"type": "text", "text": f"Bridge error: {exc}"}], "isError": True}

    is_err = not bool(res.get("ok", False))
    return {
        "content": [{"type": "text", "text": json.dumps(res, indent=2, ensure_ascii=False)}],
        "isError": is_err,
    }


def handle_request(req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

    # JSON-RPC notifications have no "id" and must not receive a response
    if req_id is None:
        return None

    if method == "initialize":
        client_version = params.get("protocolVersion") or PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": client_version,
                "capabilities": {
                    "tools": {"listChanged": False},
                },
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": SERVER_VERSION,
                },
                "instructions": (
                    "ArchRefine Blender MCP connects to a running Blender 4.2+/5.x session "
                    "via the included GPL-3.0 localhost TCP bridge (127.0.0.1:9876). "
                    "Call blender_ping or blender_scene_summary first to inspect the live scene."
                ),
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = str(params.get("name", ""))
        tool_args = params.get("arguments")
        result = execute_tool(tool_name, tool_args)
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}}

    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> int:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue

        if isinstance(msg, dict):
            resp = handle_request(msg)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
