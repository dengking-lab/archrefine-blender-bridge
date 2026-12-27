---
name: archrefine-blender
description: Inspect 3D .glb files with an interactive WebGL studio & Cycles-to-WebGL PBR Health Auditor MCP App, save/rollback safe Blender checkpoints, and drive a live Blender 4.2+/5.x viewport via the open-source ArchRefine Blender MCP server.
---

# ArchRefine Blender MCP & 3D Studio

Use the `archrefine-blender_studio` MCP server tools whenever the user wants to:
- **Inspect or audit a `.glb` 3D model**: call `blender_glb_audit(filepath="...")` to run a <5ms binary glTF 2.0 PBR audit (Draco compression, embedded textures, white-fallback Cycles materials, missing UV0/normals) and render an interactive 360° Three.js 3D preview card inline.
- **Open the interactive 3D Studio & Checkpoint Console**: call `open_3d_studio()` (or pass `filepath="..."`) to open the side-pane / full-page 3D Studio with Dark/Light/Blue Hour studio moods, Clay toggle, HD PNG snapshot, and 1-click Rollback.
- **Protect a live Blender session before edits**: call `blender_checkpoint(label="...")` before running destructive geometry/material operations, and `blender_rollback()` to restore if needed.
- **Inspect or control a live Blender 4.2+/5.x viewport**: call `blender_ping`, `blender_scene_summary`, `blender_set_shading`, `blender_set_camera`, `blender_save_snapshot`, or `blender_reload_file`.
