#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""ArchRefine Blender MCP Server v1.4.0 (Open-Source Community Edition — Official Blender Lab MCP Co-Pilot Sidecar).

Zero-dependency Python Model Context Protocol (MCP) stdio server with an
Antigravity-native MCP App interactive 3D GLB Viewer & PBR Health Auditor UI
(`ui://archrefine/studio.html`), lightweight main-thread viewport preview
(`blender_viewport_preview`), Blender 5.3 Vulkan/DLSS/3DGS telemetry,
KHR_materials_dispersion & Post-AI 3D mesh auditing, safe checkpoint/rollback
snapshots, and a token-authenticated GPL-3.0 localhost TCP bridge add-on
(v1.2.0, configurable port, default 127.0.0.1:9876).

Environment variables:
  BLENDER_BRIDGE_HOST        Localhost bridge host (default: 127.0.0.1)
  ARCHREFINE_BRIDGE_PORT     Localhost bridge TCP port (fallback: BLENDER_BRIDGE_PORT, default: 9876)
  ARCHREFINE_BRIDGE_TOKEN    Optional explicit auth token (otherwise auto-read from ~/.archrefine/bridge_token)
  ARCHREFINE_BRIDGE_TOKEN_FILE Optional custom path to local bridge token file
  BLENDER_BRIDGE_TIMEOUT     Socket timeout in seconds (default: 10.0)
  ARCHREFINE_CHECKPOINT_DIR  Directory for checkpoint snapshots (default: ~/.archrefine_checkpoints)
  ARCHREFINE_APP_HTML        Optional override path to studio.html for live UI development
"""

from __future__ import annotations

import base64
import datetime
import json
import os
import re
import socket
import struct
import sys
import uuid
from typing import Any, Dict, List, Optional

SERVER_NAME = "archrefine-blender-mcp"
SERVER_VERSION = "1.4.0"
PROTOCOL_VERSION = "2024-11-05"
APP_URI = "ui://archrefine/studio.html"
APP_MIME = "text/html;profile=mcp-app"

DEFAULT_HOST = os.environ.get("BLENDER_BRIDGE_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("ARCHREFINE_BRIDGE_PORT") or os.environ.get("BLENDER_BRIDGE_PORT") or "9876")
DEFAULT_TIMEOUT = float(os.environ.get("BLENDER_BRIDGE_TIMEOUT", "10.0"))
DEFAULT_TOKEN_FILE = os.environ.get(
    "ARCHREFINE_BRIDGE_TOKEN_FILE",
    os.path.join(os.path.expanduser("~"), ".archrefine", "bridge_token"),
)
MAX_GLB_BYTES = 15 * 1024 * 1024  # 15 MiB ceiling for app-only base64 streaming


def get_bridge_token(explicit_token: Optional[str] = None) -> str:
    """Resolve local Bridge v1.1+ auth token from argument, env var, or ~/.archrefine/bridge_token."""
    if explicit_token:
        return str(explicit_token).strip()
    env_tok = (os.environ.get("ARCHREFINE_BRIDGE_TOKEN") or os.environ.get("BLENDER_BRIDGE_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    if DEFAULT_TOKEN_FILE and os.path.isfile(DEFAULT_TOKEN_FILE):
        try:
            with open(DEFAULT_TOKEN_FILE, "r", encoding="utf-8") as f:
                tok = f.read().strip()
            if tok:
                return tok
        except Exception:
            pass
    return ""


def _checkpoint_dir() -> str:
    d = os.environ.get("ARCHREFINE_CHECKPOINT_DIR") or os.path.join(
        os.path.expanduser("~"), ".archrefine_checkpoints"
    )
    os.makedirs(d, exist_ok=True)
    return d


def _manifest_path() -> str:
    return os.path.join(_checkpoint_dir(), "manifest.json")


def _load_checkpoints() -> List[Dict[str, Any]]:
    p = _manifest_path()
    if not os.path.isfile(p):
        return []
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_checkpoints(items: List[Dict[str, Any]]) -> None:
    p = _manifest_path()
    with open(p, "w", encoding="utf-8") as f:
        json.dump(items[-50:], f, indent=2, ensure_ascii=False)


def _read_app_html() -> str:
    override = os.environ.get("ARCHREFINE_APP_HTML")
    candidates = [
        override,
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "studio.html"),
        os.path.join(sys.prefix, "share", "archrefine-blender-mcp", "ui", "studio.html"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
    return (
        "<!DOCTYPE html><html><body style='background:#0b0b0e;color:#f5f5f7;font-family:system-ui;padding:24px'>"
        "<h2>ArchRefine 3D Studio UI missing</h2><p>Expected ui/studio.html alongside mcp_server.py.</p>"
        "</body></html>"
    )


def audit_glb_file(filepath: str) -> Dict[str, Any]:
    """Pure-stdlib binary glTF 2.0 (.glb) PBR & WebGL health auditor (<5ms, zero deps)."""
    abs_path = os.path.abspath(os.path.expanduser(filepath))
    if not os.path.isfile(abs_path):
        return {"ok": False, "error": f"GLB file not found: {abs_path}"}

    file_size = os.path.getsize(abs_path)
    with open(abs_path, "rb") as f:
        header = f.read(12)
        if len(header) < 12:
            return {"ok": False, "error": "File is too small to be a valid binary glTF (.glb)."}
        magic, version, _total_len = struct.unpack("<4sII", header)
        if magic != b"glTF":
            return {"ok": False, "error": "Invalid GLB magic header (expected binary .glb, not ASCII .gltf)."}
        chunk_hdr = f.read(8)
        if len(chunk_hdr) < 8:
            return {"ok": False, "error": "Missing JSON chunk header in GLB."}
        chunk_len, chunk_type = struct.unpack("<II", chunk_hdr)
        if chunk_type != 0x4E4F534A:  # 'JSON'
            return {"ok": False, "error": "First GLB chunk is not JSON."}
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))

    meshes = gltf.get("meshes") or []
    materials = gltf.get("materials") or []
    textures = gltf.get("textures") or []
    images = gltf.get("images") or []
    accessors = gltf.get("accessors") or []
    animations = gltf.get("animations") or []
    extensions_used = gltf.get("extensionsUsed") or []
    has_draco = "KHR_draco_mesh_compression" in extensions_used
    has_dispersion = "KHR_materials_dispersion" in extensions_used
    has_transmission = "KHR_materials_transmission" in extensions_used
    has_ior = "KHR_materials_ior" in extensions_used
    has_volume = "KHR_materials_volume" in extensions_used

    primitives = 0
    triangles = 0
    missing_uv_prims = 0
    missing_normal_prims = 0
    for m in meshes:
        for prim in m.get("primitives") or []:
            primitives += 1
            attrs = prim.get("attributes") or {}
            if "TEXCOORD_0" not in attrs:
                missing_uv_prims += 1
            if "NORMAL" not in attrs:
                missing_normal_prims += 1
            idx = prim.get("indices")
            if isinstance(idx, int) and 0 <= idx < len(accessors):
                triangles += int(accessors[idx].get("count", 0)) // 3
            else:
                pos = attrs.get("POSITION")
                if isinstance(pos, int) and 0 <= pos < len(accessors):
                    triangles += int(accessors[pos].get("count", 0)) // 3

    white_fallback_mats: List[str] = []
    dispersion_mats: List[str] = []
    transmission_mats: List[str] = []
    untextured_mats = 0
    mat_signatures: Dict[str, List[str]] = {}
    for idx, mat in enumerate(materials):
        mname = mat.get("name") or f"Material_{idx}"
        pbr = mat.get("pbrMetallicRoughness") or {}
        m_exts = mat.get("extensions") or {}
        if "KHR_materials_dispersion" in m_exts:
            has_dispersion = True
            dispersion_mats.append(mname)
        if "KHR_materials_transmission" in m_exts:
            has_transmission = True
            transmission_mats.append(mname)
        has_tex = any(
            [
                "baseColorTexture" in pbr,
                "metallicRoughnessTexture" in pbr,
                "normalTexture" in mat,
                "emissiveTexture" in mat,
                "occlusionTexture" in mat,
            ]
        )
        if not has_tex:
            untextured_mats += 1
            bc = pbr.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0])
            if len(bc) >= 3 and bc[0] > 0.85 and bc[1] > 0.85 and bc[2] > 0.85:
                white_fallback_mats.append(mname)
            sig = json.dumps({
                "bc": [round(float(x), 3) for x in bc[:4]],
                "m": round(float(pbr.get("metallicFactor", 1.0)), 3),
                "r": round(float(pbr.get("roughnessFactor", 1.0)), 3),
                "exts": sorted(m_exts.keys()),
            }, sort_keys=True)
            mat_signatures.setdefault(sig, []).append(mname)

    duplicate_mat_groups = [names for names in mat_signatures.values() if len(names) > 1]
    duplicate_mat_count = sum(len(g) - 1 for g in duplicate_mat_groups)

    score = 100
    findings: List[Dict[str, str]] = []
    post_ai_warnings: List[str] = []
    if file_size > 2 * 1024 * 1024:
        score -= 15
        findings.append({
            "severity": "warn",
            "title": f"Heavy WebGL payload ({file_size / (1024 * 1024):.2f} MB)",
            "detail": "Enable Draco compression (level 6) and pack JPEG textures (quality 86-88) to target < 1.2 MB.",
        })
    else:
        findings.append({
            "severity": "ok",
            "title": f"Fast WebGL payload ({file_size / 1024:.1f} KB)",
            "detail": "Loads rapidly on desktop and mobile browsers.",
        })

    if has_draco:
        findings.append({
            "severity": "ok",
            "title": "Draco mesh compression active",
            "detail": "KHR_draco_mesh_compression detected.",
        })
    elif file_size > 512 * 1024:
        score -= 10
        findings.append({
            "severity": "warn",
            "title": "Draco compression disabled",
            "detail": "Enable export_draco_mesh_compression_enable=True to shrink geometry 60-85%.",
        })

    if has_dispersion:
        score -= 5
        mat_list = ", ".join(dispersion_mats[:4]) if dispersion_mats else "extension declared"
        findings.append({
            "severity": "warn",
            "title": f"Blender 5.3 KHR_materials_dispersion detected ({len(dispersion_mats) or 1} material(s))",
            "detail": (
                f"Chromatic glass/gemstone dispersion ({mat_list}) requires Three.js r164+ / <model-viewer> 4.x "
                "WebGL2 transmission pass; older WebGL viewers silently ignore dispersion."
            ),
        })

    if has_transmission:
        mat_list = ", ".join(transmission_mats[:4]) if transmission_mats else "extension declared"
        if not has_ior and not has_volume:
            score -= 6
            findings.append({
                "severity": "warn",
                "title": f"KHR_materials_transmission without IOR/Volume ({len(transmission_mats) or 1} material(s))",
                "detail": f"Transmissive material(s) ({mat_list}) lack KHR_materials_ior or KHR_materials_volume; refraction may look flat or milky in WebGL.",
            })
        else:
            findings.append({
                "severity": "ok",
                "title": f"KHR_materials_transmission active ({len(transmission_mats) or 1} material(s))",
                "detail": f"Physical glass refraction enabled ({mat_list}); verify mobile GPU frame budget with multi-pass transmission.",
            })

    if len(images) == 0 and len(materials) > 0:
        score -= 25
        findings.append({
            "severity": "error",
            "title": "0 embedded PBR textures detected",
            "detail": "Cycles procedural nodes (Noise/Voronoi/ColorRamp) are dropped by glTF 2.0 unless baked and packed via img.pack().",
        })
    elif len(images) > 0:
        findings.append({
            "severity": "ok",
            "title": f"{len(images)} embedded PBR image(s) packed",
            "detail": "Textures are self-contained inside the GLB for 1:1 Cycles <-> WebGL fidelity.",
        })

    if white_fallback_mats:
        score -= min(25, 8 * len(white_fallback_mats))
        sample_names = ", ".join(white_fallback_mats[:5])
        findings.append({
            "severity": "warn",
            "title": f"{len(white_fallback_mats)} bright-white untextured material(s)",
            "detail": f"Likely Cycles procedural fallback in WebGL: {sample_names}",
        })

    if duplicate_mat_count > 0:
        score -= min(10, 3 * duplicate_mat_count)
        msg = f"{duplicate_mat_count} duplicate untextured material slot(s) across {len(duplicate_mat_groups)} identical signature(s)"
        post_ai_warnings.append(msg)
        findings.append({
            "severity": "warn",
            "title": f"Post-AI 3D: {duplicate_mat_count} duplicate material slot(s)",
            "detail": "Consolidate redundant materials and apply calibrated packed PBR shaders before publishing.",
        })

    if missing_uv_prims > 0:
        score -= 10
        post_ai_warnings.append(f"{missing_uv_prims} primitive(s) missing TEXCOORD_0 UVs")
        findings.append({
            "severity": "warn",
            "title": f"{missing_uv_prims} primitive(s) missing UV0 (TEXCOORD_0)",
            "detail": "Image-backed PBR textures cannot map cleanly without UV coordinates.",
        })

    if missing_normal_prims > 0:
        score -= 10
        post_ai_warnings.append(f"{missing_normal_prims} primitive(s) missing explicit normals")
        findings.append({
            "severity": "warn",
            "title": f"{missing_normal_prims} primitive(s) missing explicit normals",
            "detail": "Add WeightedNormal + sharp crease splits before export to prevent pillow shading.",
        })

    is_triangle_soup = triangles > 80000
    if triangles > 250000:
        score -= 15
        msg = f"Severe Post-AI 3D triangle soup ({triangles:,} tris > 250,000)"
        post_ai_warnings.append(msg)
        findings.append({
            "severity": "warn",
            "title": f"Severe triangle budget ({triangles:,} tris)",
            "detail": "Typical of unoptimized Tripo/Meshy/Hunyuan3D/Rodin exports. Decimate + bake normal maps for 60 fps mobile WebGL.",
        })
    elif triangles > 80000:
        score -= 8
        msg = f"Post-AI 3D triangle soup warning ({triangles:,} tris > 80,000)"
        post_ai_warnings.append(msg)
        findings.append({
            "severity": "warn",
            "title": f"Post-AI 3D triangle-soup warning ({triangles:,} tris > 80k)",
            "detail": "High polygon density (>80k tris) degrades mobile WebGL & AR loading. Run ArchRefine refine_surfaces / decimation.",
        })

    if animations:
        anim_names = [a.get("name") or f"Clip_{i}" for i, a in enumerate(animations)]
        findings.append({
            "severity": "ok",
            "title": f"{len(animations)} animation clip(s) embedded",
            "detail": f"Interactive playback/exploded scrubbing supported ({', '.join(anim_names[:4])}).",
        })
    else:
        anim_names = []

    score = max(0, min(100, score))
    return {
        "ok": True,
        "filepath": abs_path,
        "filename": os.path.basename(abs_path),
        "gltfVersion": version,
        "fileSizeBytes": file_size,
        "score": score,
        "meshes": len(meshes),
        "primitives": primitives,
        "triangles": triangles,
        "materials": len(materials),
        "textures": len(textures),
        "embeddedImages": len(images),
        "animationsCount": len(animations),
        "animationNames": anim_names,
        "hasDraco": has_draco,
        "extensionsUsed": extensions_used,
        "blender53Extensions": {
            "hasDispersion": has_dispersion,
            "hasTransmission": has_transmission,
            "hasIor": has_ior,
            "hasVolume": has_volume,
            "dispersionMaterials": dispersion_mats[:12],
            "transmissionMaterials": transmission_mats[:12],
        },
        "postAi3dHealth": {
            "isTriangleSoup": is_triangle_soup,
            "triangleThreshold": 80000,
            "duplicateMaterialSlots": duplicate_mat_count,
            "missingUvPrimitives": missing_uv_prims,
            "warnings": post_ai_warnings,
        },
        "whiteFallbackMaterials": white_fallback_mats[:12],
        "missingUvPrimitives": missing_uv_prims,
        "missingNormalPrimitives": missing_normal_prims,
        "findings": findings,
    }


TOOLS: List[Dict[str, Any]] = [
    {
        "name": "open_3d_studio",
        "title": "ArchRefine 3D Studio",
        "description": (
            "Open the interactive ArchRefine 3D Studio & PBR Health Auditor UI "
            "(inline or side pane). Optionally pass a local .glb filepath to inspect "
            "and audit immediately; with empty arguments {}, opens the interactive "
            "3D viewer, live Blender bridge status, and checkpoint rollback console."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": "Optional absolute path to a local .glb file to load and audit immediately.",
                }
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Open ArchRefine 3D Studio",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "_meta": {
            "ui": {"resourceUri": APP_URI},
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "ArchRefine 3D"},
                    {"type": "global", "title": "ArchRefine 3D Studio"},
                ]
            },
        },
    },
    {
        "name": "blender_glb_audit",
        "title": "GLB PBR, Blender 5.3 Dispersion & Post-AI 3D Health Auditor",
        "description": (
            "Read-only local binary glTF 2.0 (.glb) auditor (<5ms, zero network): checks WebGL payload weight, "
            "Draco compression, Blender 5.3 KHR_materials_dispersion & KHR_materials_transmission compatibility, "
            "Post-AI 3D mesh health (>80k triangle soup, duplicate material slots, missing UV0/normals), "
            "embedded PBR textures, animation clips, and renders an inline 360-degree WebGL preview card."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Absolute path to a local .glb file to audit and preview.",
                }
            },
            "required": ["filepath"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Audit GLB PBR Health & Preview 3D",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "_meta": {
            "ui": {"resourceUri": APP_URI},
        },
    },
    {
        "name": "blender_checkpoint",
        "description": (
            "Create a labeled, timestamped, compressed .blend checkpoint snapshot via the "
            "live Blender bridge before making risky geometry or material edits. Enables "
            "1-click rollback via blender_rollback."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {
                    "type": "string",
                    "description": "Short human-readable checkpoint label (e.g. 'before_bevel', 'lighting_v2').",
                    "default": "checkpoint",
                }
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Save Blender Checkpoint",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": False,
        },
    },
    {
        "name": "blender_rollback",
        "description": (
            "List saved checkpoints or roll back the live Blender session to a previous "
            "checkpoint snapshot (latest by default, or a specific checkpoint_id)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "checkpoint_id": {
                    "type": "string",
                    "description": "Optional checkpoint ID to restore. Omit to restore the most recent checkpoint.",
                },
                "list_only": {
                    "type": "boolean",
                    "description": "Set true to list available checkpoints without modifying the open Blender scene.",
                    "default": False,
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Rollback Blender Checkpoint",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "blender_ping",
        "description": (
            "Read-only ping to the local Blender 4.2+/5.3+ bridge (127.0.0.1:<port>, 0600 local token auth). "
            "Returns bridge version, Blender version, active GPU/Vulkan backend, Cycles denoiser/DLSS support, "
            "Point Cloud / 3DGS Splat point budget, active .blend filepath, and scene asset counts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Ping Live Blender Bridge & 5.3 Telemetry",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "blender_scene_summary",
        "description": (
            "Read-only inspection of the active Blender scene over localhost bridge: returns active filepath, "
            "render engine, collection hierarchy with object counts, camera list, active camera, "
            "GPU/Vulkan backend, Cycles denoiser/DLSS capabilities, and 3DGS/PointCloud point budget."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Summarize Active Blender Scene & 5.3 Capabilities",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "blender_viewport_preview",
        "description": (
            "Capture a lightweight main-thread OpenGL/Workbench PNG snapshot (default 512x512) from the live "
            "Blender 3D Viewport via bpy.app.timers so multimodal AI agents can visually verify scene edits "
            "without mutating scene geometry. Saves locally under ~/.archrefine/previews/ (or optional filepath). "
            "For deterministic 2x2 Quad-View contact sheets and Auto-GPU Cycles renders, use ArchRefine Studio Pro."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {
                    "type": "integer",
                    "minimum": 128,
                    "maximum": 1920,
                    "default": 512,
                    "description": "Output preview width in pixels (128-1920, default 512).",
                },
                "height": {
                    "type": "integer",
                    "minimum": 128,
                    "maximum": 1920,
                    "default": 512,
                    "description": "Output preview height in pixels (128-1920, default 512).",
                },
                "shading": {
                    "type": "string",
                    "enum": ["WIREFRAME", "SOLID", "MATERIAL", "RENDERED"],
                    "description": "Optional temporary viewport shading mode before capturing.",
                },
                "filepath": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Optional absolute local PNG output path (defaults to ~/.archrefine/previews/).",
                },
                "return_base64": {
                    "type": "boolean",
                    "default": True,
                    "description": "Return inline PNG image content block for multimodal visual inspection (default true).",
                },
            },
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Capture Lightweight 3D Viewport Preview PNG",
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
    # App-only tools (hidden from model, callable exclusively by ui://archrefine/studio.html)
    {
        "name": "app_load_glb",
        "description": "App-only read-only helper: stream a local .glb file (<=15 MiB) as base64 to the interactive 3D viewer UI.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Absolute local path to a .glb file (<=15 MiB).",
                },
            },
            "required": ["filepath"],
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Stream Local GLB to 3D Studio UI",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_studio_state",
        "description": "App-only read-only helper: refresh live localhost Blender bridge ping and saved checkpoint list for the 3D Studio UI.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {
            "title": "Refresh 3D Studio Bridge & Checkpoint State",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
]

RESOURCES: List[Dict[str, Any]] = [
    {
        "uri": APP_URI,
        "name": "ArchRefine 3D Studio & PBR Auditor",
        "description": (
            "Interactive 360-degree Three.js GLB viewer, Cycles-to-WebGL PBR health auditor, "
            "and Blender checkpoint/rollback console."
        ),
        "mimeType": APP_MIME,
        "_meta": {
            "ui": {
                "prefersBorder": False,
                "csp": {
                    "resourceDomains": ["https://cdn.jsdelivr.net", "https://archrefine.com"],
                    "connectDomains": ["https://cdn.jsdelivr.net", "https://archrefine.com"],
                },
            }
        },
    }
]


def query_blender_bridge(
    payload: Dict[str, Any],
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    timeout: float = DEFAULT_TIMEOUT,
    token: Optional[str] = None,
) -> Dict[str, Any]:
    """Send a single newline-delimited JSON command (with local auth token) to the Blender localhost TCP bridge."""
    wire = dict(payload or {})
    tok = get_bridge_token(token or wire.get("token"))
    if tok:
        wire["token"] = tok
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall((json.dumps(wire, ensure_ascii=False) + "\n").encode("utf-8"))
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


def _try_bridge_ping() -> Dict[str, Any]:
    try:
        return query_blender_bridge({"action": "ping"}, timeout=1.5)
    except Exception as exc:
        return {"ok": False, "connected": False, "error": str(exc)}


def _json_result(data: Dict[str, Any], is_err: bool = False) -> Dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(data, indent=2, ensure_ascii=False)}],
        "structuredContent": data,
        "isError": is_err,
    }


def execute_tool(name: str, arguments: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    args = arguments or {}

    if name == "open_3d_studio":
        filepath = str(args.get("filepath") or "").strip()
        audit = audit_glb_file(filepath) if filepath else None
        bridge = _try_bridge_ping()
        checkpoints = list(reversed(_load_checkpoints()))[:20]
        state = {
            "ok": True,
            "mode": "audit" if audit else "studio",
            "audit": audit,
            "bridge": bridge,
            "checkpoints": checkpoints,
            "bridgeEndpoint": f"{DEFAULT_HOST}:{DEFAULT_PORT}",
        }
        summary = (
            f"Opened ArchRefine 3D Studio for {audit['filename']} (PBR score {audit['score']}/100)."
            if audit and audit.get("ok")
            else f"Opened ArchRefine 3D Studio (Blender bridge: {'connected' if bridge.get('ok') else 'offline'}, {len(checkpoints)} saved checkpoint(s))."
        )
        return {
            "content": [{"type": "text", "text": summary}],
            "structuredContent": state,
            "isError": False,
        }

    if name == "blender_glb_audit":
        filepath = str(args.get("filepath") or "").strip()
        if not filepath:
            return _json_result({"ok": False, "error": "Missing required argument: filepath"}, is_err=True)
        audit = audit_glb_file(filepath)
        if not audit.get("ok"):
            return _json_result(audit, is_err=True)
        bridge = _try_bridge_ping()
        checkpoints = list(reversed(_load_checkpoints()))[:10]
        payload = {
            "ok": True,
            "mode": "audit",
            "audit": audit,
            "bridge": bridge,
            "checkpoints": checkpoints,
            "bridgeEndpoint": f"{DEFAULT_HOST}:{DEFAULT_PORT}",
        }
        return _json_result(payload, is_err=False)

    if name == "app_load_glb":
        filepath = str(args.get("filepath") or "").strip()
        abs_path = os.path.abspath(os.path.expanduser(filepath))
        if not abs_path or not os.path.isfile(abs_path):
            return _json_result({"ok": False, "error": f"File not found: {abs_path}"}, is_err=True)
        size = os.path.getsize(abs_path)
        if size > MAX_GLB_BYTES:
            return _json_result(
                {"ok": False, "error": f"GLB exceeds {MAX_GLB_BYTES // (1024*1024)} MiB interactive limit ({size} bytes)."},
                is_err=True,
            )
        with open(abs_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        return {
            "content": [{"type": "text", "text": f"Loaded {os.path.basename(abs_path)} ({size} bytes)."}],
            "structuredContent": {
                "ok": True,
                "filename": os.path.basename(abs_path),
                "filepath": abs_path,
                "sizeBytes": size,
                "base64": b64,
            },
            "isError": False,
        }

    if name == "app_studio_state":
        bridge = _try_bridge_ping()
        checkpoints = list(reversed(_load_checkpoints()))[:20]
        return _json_result(
            {
                "ok": True,
                "bridge": bridge,
                "checkpoints": checkpoints,
                "bridgeEndpoint": f"{DEFAULT_HOST}:{DEFAULT_PORT}",
            }
        )

    if name == "blender_checkpoint":
        raw_label = str(args.get("label") or "checkpoint").strip()
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", raw_label).strip("_")[:32] or "checkpoint"
        ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        cp_id = f"cp_{ts}_{uuid.uuid4().hex[:6]}"
        dst = os.path.join(_checkpoint_dir(), f"{cp_id}_{slug}.blend")
        try:
            res = query_blender_bridge({"action": "save_copy", "filepath": dst})
        except OSError as exc:
            return _json_result(
                {
                    "ok": False,
                    "error": f"Could not connect to Blender Bridge at {DEFAULT_HOST}:{DEFAULT_PORT} ({exc}).",
                },
                is_err=True,
            )
        if not res.get("ok"):
            return _json_result(res, is_err=True)
        entry = {
            "id": cp_id,
            "label": raw_label,
            "filepath": dst,
            "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "sizeBytes": os.path.getsize(dst) if os.path.isfile(dst) else 0,
        }
        items = _load_checkpoints()
        items.append(entry)
        _save_checkpoints(items)
        return _json_result({"ok": True, "checkpoint": entry, "totalCheckpoints": len(items)})

    if name == "blender_rollback":
        items = _load_checkpoints()
        if bool(args.get("list_only")):
            return _json_result({"ok": True, "checkpoints": list(reversed(items))})
        if not items:
            return _json_result({"ok": False, "error": "No saved checkpoints found."}, is_err=True)
        req_id = str(args.get("checkpoint_id") or "").strip()
        target = None
        if req_id:
            for item in reversed(items):
                if item.get("id") == req_id or item.get("label") == req_id:
                    target = item
                    break
            if not target:
                return _json_result({"ok": False, "error": f"Checkpoint not found: {req_id}"}, is_err=True)
        else:
            target = items[-1]
        if not os.path.isfile(target["filepath"]):
            return _json_result(
                {"ok": False, "error": f"Checkpoint file missing on disk: {target['filepath']}"},
                is_err=True,
            )
        try:
            res = query_blender_bridge({"action": "reload_file", "filepath": target["filepath"]})
        except OSError as exc:
            return _json_result(
                {
                    "ok": False,
                    "error": f"Could not connect to Blender Bridge at {DEFAULT_HOST}:{DEFAULT_PORT} ({exc}).",
                },
                is_err=True,
            )
        if not res.get("ok"):
            return _json_result(res, is_err=True)
        return _json_result({"ok": True, "restored": target})

    # Core direct Blender bridge commands
    if name == "blender_ping":
        bridge_payload: Dict[str, Any] = {"action": "ping"}
    elif name == "blender_scene_summary":
        bridge_payload = {"action": "scene_summary"}
    elif name == "blender_viewport_preview":
        w = max(128, min(1920, int(args.get("width", 512))))
        h = max(128, min(1920, int(args.get("height", 512))))
        bridge_payload = {
            "action": "viewport_preview",
            "width": w,
            "height": h,
            "return_base64": bool(args.get("return_base64", True)),
        }
        if args.get("shading"):
            bridge_payload["shading"] = str(args["shading"]).upper()
        if args.get("filepath"):
            bridge_payload["filepath"] = str(args["filepath"]).strip()
    elif name == "blender_set_shading":
        shading = str(args.get("shading", "MATERIAL")).upper()
        if shading not in ("WIREFRAME", "SOLID", "MATERIAL", "RENDERED"):
            return _json_result({"ok": False, "error": f"Invalid shading mode: {shading}"}, is_err=True)
        bridge_payload = {"action": "set_shading", "shading": shading}
    elif name == "blender_set_camera":
        camera = str(args.get("camera", "")).strip()
        if not camera:
            return _json_result({"ok": False, "error": "Missing required argument: camera"}, is_err=True)
        bridge_payload = {"action": "set_camera", "camera": camera}
    elif name == "blender_save_snapshot":
        filepath = str(args.get("filepath", "")).strip()
        if not filepath:
            return _json_result({"ok": False, "error": "Missing required argument: filepath"}, is_err=True)
        bridge_payload = {"action": "save_copy", "filepath": filepath}
    elif name == "blender_reload_file":
        filepath = str(args.get("filepath", "")).strip()
        if not filepath:
            return _json_result({"ok": False, "error": "Missing required argument: filepath"}, is_err=True)
        bridge_payload = {"action": "reload_file", "filepath": filepath}
    else:
        return _json_result({"ok": False, "error": f"Unknown tool: {name}"}, is_err=True)

    try:
        res = query_blender_bridge(bridge_payload)
    except OSError as exc:
        msg = (
            f"Could not connect to Blender Bridge at {DEFAULT_HOST}:{DEFAULT_PORT} ({exc}). "
            "Open Blender 4.2+/5.3+, install archrefine_bridge-1.2.0.zip, and click "
            "'Start Live Bridge' in View3D > N > ArchRefine."
        )
        return {"content": [{"type": "text", "text": msg}], "isError": True}
    except Exception as exc:
        return {"content": [{"type": "text", "text": f"Bridge error: {exc}"}], "isError": True}

    is_err = not bool(res.get("ok", False))
    if name == "blender_viewport_preview" and not is_err:
        b64_img = res.pop("base64", None)
        content_blocks: List[Dict[str, Any]] = [
            {"type": "text", "text": json.dumps(res, indent=2, ensure_ascii=False)}
        ]
        if b64_img:
            content_blocks.append({"type": "image", "data": b64_img, "mimeType": "image/png"})
        return {
            "content": content_blocks,
            "structuredContent": res,
            "isError": False,
        }
    return _json_result(res, is_err=is_err)


def handle_request(req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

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
                    "resources": {"subscribe": False, "listChanged": False},
                },
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": SERVER_VERSION,
                },
                "instructions": (
                    "ArchRefine Blender MCP v1.4.0 is the Official Blender Lab MCP Co-Pilot Sidecar: "
                    "connects to Blender 4.2+/5.3+ via a 0600-token-secured GPL-3.0 localhost TCP bridge v1.2.0 "
                    "(configurable port, default 127.0.0.1:9876), adds safe checkpoint/rollback snapshots, "
                    "lightweight main-thread viewport previews (blender_viewport_preview), Blender 5.3 "
                    "Vulkan/DLSS/3DGS telemetry, and an interactive 3D GLB Viewer & Blender 5.3 Dispersion / "
                    "Post-AI 3D PBR Health Auditor MCP App (open_3d_studio, blender_glb_audit)."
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
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": RESOURCES}}

    if method == "resources/read":
        uri = str(params.get("uri") or "")
        if uri == APP_URI:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "contents": [
                        {
                            "uri": APP_URI,
                            "mimeType": APP_MIME,
                            "text": _read_app_html(),
                            "_meta": RESOURCES[0]["_meta"],
                        }
                    ]
                },
            }
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32002, "message": f"Resource not found: {uri}"},
        }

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
