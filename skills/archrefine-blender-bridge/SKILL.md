---
name: archrefine-blender-bridge
description: Control and inspect a local Blender 4.2+/5.x viewport over a zero-dependency stdio MCP server and localhost TCP bridge (127.0.0.1:9876). Use when connecting AI agents to Blender scenes, switching shading or cameras, saving render snapshots, or reloading .blend files safely on Blender's main thread.
---

# ArchRefine Blender Bridge MCP Skill

Use this skill when interacting with Blender 4.2+ / 5.x through the `archrefine-blender-mcp` stdio server (`mcp_server.py`) and its localhost TCP bridge (`127.0.0.1:9876`).

## Available MCP Tools

1. `blender_ping` — Check whether the Blender Live Bridge add-on is running and inspect Blender version and object count.
2. `blender_scene_summary` — Read active render engine, cameras, active camera, and scene metadata.
3. `blender_set_shading` — Switch viewport shading mode safely on Blender's main UI thread.
4. `blender_set_camera` — Activate a named camera in the scene.
5. `blender_save_snapshot` — Trigger a viewport/render snapshot save to a local path.
6. `blender_reload_file` — Reload the current `.blend` file cleanly.

## Standard Workflow

1. Call `blender_ping` first to confirm the Blender add-on (`ArchRefine` sidebar -> `Start Live Bridge`) is listening on `127.0.0.1:9876`.
2. Call `blender_scene_summary` before modifying cameras or shading so camera names and render settings are verified rather than guessed.
3. Perform targeted camera, shading, or snapshot operations one step at a time and inspect returned JSON status fields (`ok`).
4. When modifying `mcp_server.py`, preserve zero external dependencies (Python stdlib only), keep stdout strictly reserved for JSON-RPC 2.0 messages, and verify with `python3 tests/test_mcp_protocol.py`.
