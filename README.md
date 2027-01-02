# ArchRefine Blender MCP Server — Official Blender Lab MCP Co-Pilot Sidecar (Open-Source GPL-3.0)

[![CI](https://github.com/dengking-lab/archrefine-blender-bridge/actions/workflows/ci.yml/badge.svg)](https://github.com/dengking-lab/archrefine-blender-bridge/actions/workflows/ci.yml)
[![Blender 4.2+ / 5.3+](https://img.shields.io/badge/Blender-4.2%2B%20%7C%205.3%2B-orange.svg)](https://www.blender.org)
[![MCP stdio + MCP App UI](https://img.shields.io/badge/MCP-stdio%20%2B%20Interactive%203D%20App-8b5cf6.svg)](https://modelcontextprotocol.io)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPL--3.0--or--later-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Live 3D Demos](https://img.shields.io/badge/Live%203D%20Demos-archrefine.com-0071e3.svg)](https://archrefine.com/?ref=github)
[![Free GLB Inspector](https://img.shields.io/badge/Free%20Tool-GLB%20PBR%20Inspector-30d158.svg)](https://archrefine.com/tools/glb-inspector/?ref=github)
[![Glama MCP Server](https://glama.ai/mcp/servers/dengking-lab/archrefine-blender-bridge/badge)](https://glama.ai/mcp/servers/dengking-lab/archrefine-blender-bridge)

**The Official Blender Lab MCP Co-Pilot Sidecar: a zero-dependency open-source GPL-3.0 MCP `stdio` server + `0600` local-token security layer + Checkpoint/Rollback safety net + lightweight main-thread Viewport Preview (`blender_viewport_preview`) + interactive MCP App 3D Studio & Blender 5.3 / Post-AI 3D GLB Auditor (`ui://archrefine/studio.html`) for Blender 4.2+ / 5.3+, Antigravity, Claude Desktop, Claude Code, and Cursor.**

> **Why Run ArchRefine Bridge Alongside the Official Blender Lab MCP?**  
> Official Blender MCP servers focus on raw scene manipulation — ArchRefine Bridge v1.4.0 is the **zero-friction Co-Pilot Sidecar** that adds what production agents need most: **`0600` local-token authentication** (`~/.archrefine/bridge_token`), **1-click compressed Checkpoint / Rollback safety**, **live OpenGL/Workbench Viewport Previews** so multimodal agents never edit blind, **Blender 5.3 Vulkan / DLSS / 3DGS Splat telemetry**, and an **inline 3D GLB Studio + `KHR_materials_dispersion` / Post-AI 3D triangle-soup auditor** — running cleanly on a configurable port so it never conflicts with port `9876`.

<p align="center">
  <a href="https://archrefine.com/?ref=github">
    <img src="./demo.gif" alt="ArchRefine Studio 5-Vertical Blender 5.3 & Three.js WebGL Showcase" width="840" />
  </a>
</p>

<p align="center">
  <a href="https://archrefine.com/?ref=github"><strong>Live 5-Vertical 3D WebGL Showcase</strong></a> &nbsp;·&nbsp;
  <a href="https://archrefine.com/tools/glb-inspector/?ref=github"><strong>Free GLB PBR Inspector</strong></a> &nbsp;·&nbsp;
  <a href="https://archrefine.com/free-sample/?ref=github"><strong>Free Packed .blend Sample</strong></a> &nbsp;·&nbsp;
  <a href="https://l.creem.io/github"><strong>ArchRefine Pro v1.5.0</strong></a>
</p>

---

## What's New in v1.4.0 (Official Blender Lab MCP Co-Pilot · Bridge Add-on v1.2.0)

- **Visual Feedback Loop (`blender_viewport_preview`)**: Captures a lightweight main-thread OpenGL / Workbench PNG snapshot (default `512×512`) via `bpy.app.timers` and returns an inline MCP `image` content block so multimodal AI agents never operate blind (for deterministic 2×2 Quad-View contact sheets & Auto-GPU Cycles renders, upgrade to ArchRefine Studio Pro v1.5.0).
- **Blender 5.3 Feature Detection (`blender_ping` & `blender_scene_summary`)**: Reports active GPU / **Vulkan** backend status, Cycles denoiser & **DLSS** availability, and **Point Cloud / 3DGS Gaussian Splat** object count & point budget telemetry.
- **Blender 5.3 Dispersion & Post-AI 3D GLB Auditor (`blender_glb_audit`)**: Flags `KHR_materials_dispersion` & `KHR_materials_transmission` WebGL2 compatibility, **Post-AI 3D triangle soup (`>80k` tris from Tripo/Meshy/Hunyuan3D/Rodin)**, duplicate untextured material slots, missing UV0/normals, and embedded animation clips in `<5 ms`.
- **Glama TDQS Complete Tool Metadata**: Every tool carries full MCP `annotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) and strict JSON Schema path/range constraints.
- **Local Token Authentication (`~/.archrefine/bridge_token`, `0600`) & Configurable Port**: Constant-time `hmac.compare_digest` verification + configurable TCP port (`View3D → N → ArchRefine` or `ARCHREFINE_BRIDGE_PORT`) so ArchRefine runs cleanly beside any official Blender MCP server.
- **Interactive MCP App 3D Studio (`ui://archrefine/studio.html`)**: 360° Three.js WebGL preview card + PBR Health Score + 1-click Checkpoint/Rollback console.

---

## Glama MCP Server Listing

Explore **[ArchRefine Blender MCP on Glama](https://glama.ai/mcp/servers/dengking-lab/archrefine-blender-bridge)** before installing locally:

<a href="https://glama.ai/mcp/servers/dengking-lab/archrefine-blender-bridge">
  <img width="380" height="200" src="https://glama.ai/mcp/servers/dengking-lab/archrefine-blender-bridge/badge" alt="ArchRefine Blender MCP Server on Glama" />
</a>

- Browse all exposed MCP tools, schemas, and security/quality inspection scores
- Test the MCP server online using [MCP Inspector](https://glama.ai/mcp/inspector)

---

## Architecture (Clean Process Isolation)

```text
MCP Client (Antigravity / Claude Desktop / Claude Code / Cursor)
        │  MCP stdio (JSON-RPC 2.0) + MCP App UI (ui://archrefine/studio.html)
        ▼
  mcp_server.py (archrefine-blender-mcp v1.3.0 · zero-dependency Python 3.9+)
        │  Localhost TCP JSON (127.0.0.1:<port>, auto ~/.archrefine/bridge_token auth)
        ▼
  blender_bridge_addon/ (Blender 4.2+/5.x Extension v1.1.0 · main-thread bpy.app.timers)
```

---

## Quick Start (2 Minutes)

### Step 1 — Install the Blender Bridge Add-on v1.1.0 (Blender 4.2+ / 5.x)
1. Download **`archrefine_bridge-1.1.0.zip`** from [GitHub Releases](../../releases) or [archrefine.com](https://archrefine.com/downloads/archrefine_bridge-1.1.0.zip).
2. In Blender: **`Edit → Preferences → Extensions → Install from Disk`** → select `archrefine_bridge-1.1.0.zip`.
3. Open the 3D Viewport sidebar (**`N` key** → **`ArchRefine`** tab), pick your preferred port if needed (default `9876`), and click **Start Live Bridge**. A local `0600` auth token is created automatically in `~/.archrefine/bridge_token`.

### Step 2 — Connect the MCP Server to Your AI Client

#### Option A: Run directly with `uvx` (zero manual clone)
```json
{
  "mcpServers": {
    "archrefine-blender": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/dengking-lab/archrefine-blender-bridge.git",
        "archrefine-blender-mcp"
      ]
    }
  }
}
```

#### Option B: Run from local clone (Python 3.9+, zero `pip install` needed)
```bash
git clone https://github.com/dengking-lab/archrefine-blender-bridge.git
```

Add to **Antigravity**, **Claude Desktop** (`claude_desktop_config.json`), or **Cursor** (`.cursor/mcp.json`):
```json
{
  "mcpServers": {
    "archrefine-blender": {
      "command": "python3",
      "args": ["/absolute/path/to/archrefine-blender-bridge/mcp_server.py"]
    }
  }
}
```

Or add directly in **Claude Code**:
```bash
claude mcp add archrefine-blender -- python3 /absolute/path/to/archrefine-blender-bridge/mcp_server.py
```

#### Coexisting With Another Blender MCP Bridge
Already running another Blender MCP on port `9876`? Change the **Port** field directly in Blender's `N → ArchRefine` panel (e.g. `9877`) and set `ARCHREFINE_BRIDGE_PORT=9877` (or `BLENDER_BRIDGE_PORT=9877`) in `env`—or use `blender_glb_audit` and `open_3d_studio` completely standalone without Blender open.

| Environment Variable | Default | Description |
| :--- | :--- | :--- |
| `BLENDER_BRIDGE_HOST` | `127.0.0.1` | Host where the Blender bridge add-on is listening |
| `ARCHREFINE_BRIDGE_PORT` / `BLENDER_BRIDGE_PORT` | `9876` | Configurable TCP port for the Blender bridge add-on |
| `ARCHREFINE_BRIDGE_TOKEN` | *(auto-read)* | Optional explicit token override (defaults to `~/.archrefine/bridge_token`) |
| `ARCHREFINE_CHECKPOINT_DIR` | `~/.archrefine_checkpoints` | Directory where compressed checkpoint snapshots are stored |

---

## Exposed MCP Tools (11 Model Tools + 2 App-Only Tools · Full Glama TDQS Annotations)

| MCP Tool | Interactive UI | Description |
| :--- | :---: | :--- |
| `open_3d_studio` | Side Pane & Sidebar App | Opens the interactive 3D GLB Viewer, PBR Auditor, and Blender Checkpoint console (`{}` works out of the box). |
| `blender_glb_audit` | Inline 3D Card | Audits any `.glb` (<5 ms, zero deps) for PBR parity, Blender 5.3 `KHR_materials_dispersion`/`transmission`, Post-AI 3D `>80k` triangle soup, duplicate materials & animation clips. |
| `blender_viewport_preview` | Inline PNG Image | Captures a lightweight main-thread OpenGL/Workbench PNG preview (default `512px`) so multimodal agents can visually verify live edits without mutating geometry. |
| `blender_checkpoint` | — | Saves a labeled, compressed `.blend` checkpoint snapshot before risky geometry/material edits. |
| `blender_rollback` | — | Lists or restores any saved checkpoint (or latest) back into the live Blender viewport. |
| `blender_ping` | — | Checks live Blender connection, version, GPU/Vulkan backend, Cycles denoiser/DLSS, 3DGS point budget & scene counts. |
| `blender_scene_summary` | — | Returns render engine, collection hierarchy, cameras, GPU/Vulkan backend & 3DGS/PointCloud telemetry. |
| `blender_set_shading` | — | Switches shading mode (`WIREFRAME`, `SOLID`, `MATERIAL`, `RENDERED`) across all 3D Viewports. |
| `blender_set_camera` | — | Sets a named camera active and switches 3D Viewports into camera perspective. |
| `blender_save_snapshot` | — | Saves a compressed non-destructive `.blend` working copy to a specific filepath. |
| `blender_reload_file` | — | Hot-reloads a refined `.blend` file into the active Blender viewport on the main UI thread. |

Run the end-to-end MCP + MCP App + Checkpoint + GLB Audit test suite anytime:
```bash
python3 tests/test_mcp_protocol.py
```

---

## Free Blender & WebGL Creator Utilities (Zero Sign-Up)

- **[Online GLB Viewer & PBR Health Inspector](https://archrefine.com/tools/glb-inspector/?ref=github)** — 100% local in your browser (zero uploads).
- **[Blender → Three.js Camera & FOV Converter](https://archrefine.com/tools/camera-converter/?ref=github)** — Convert Blender `+Z up` coordinates & mm focal lengths to exact Three.js `+Y up` presets.
- **[Free Packed `.blend` Sample (`KŌRO 01` Alabaster Lamp, 1.2 MB)](https://archrefine.com/free-sample/?ref=github)** — 6 packed 1024px PBR textures with 1:1 Cycles ↔ WebGL parity.

---

## Optional Commercial Upgrade: ArchRefine Studio Pro v1.5.0 (24 Tools)

Need deterministic Auto-GPU commercial production pipelines on top of this free Co-Pilot sidecar? **[ArchRefine Studio Pro v1.5.0](https://l.creem.io/github)** adds 24 production tools including **`explode_assembly`**, **`render_exploded_callout`** (SVG + PNG), **`mesh_print_audit`**, **`synthetic_vision_dataset`** (YOLO + COCO), **Auto-GPU Cycles Acceleration**, **2×2 Quad-View Sheets**, **AI Video Control-Pass Exporter**, **Procedural PBR Auto-Baker**, and **White-Label Interactive Explode/Assemble 3D Client Decks**:

- **Auto-GPU Cycles Acceleration (5–15× Faster)** — Automatically activates Apple Silicon Metal, NVIDIA OptiX/CUDA, AMD HIP, or Intel oneAPI with seamless CPU fallback.
- **2×2 Labeled Quad-View Diagnostic Sheets (`quad_view=True`)** — Pure NumPy + stdlib zero-Pillow 4-angle contact sheets that cut AI vision token usage ~75%.
- **Transparent RGBA PNG + Radial-Feathered Shadow Catcher + CSV SKU Batch** — Render Amazon/Shopify cutouts with realistic soft ground contact shadows across `16:9`, `1:1`, `4:5`, and `9:16` directly from a CSV SKU table.
- **360° Studio Turntable Video Engine (`render_turntable`)** — Seamless 360° orbit H.264 MP4 & VP9 Alpha WebM reels in `1:1`, `16:9`, `4:5`, and `9:16` with FOV-safe framing.
- **1-Command CAD / `.glb` → White-Label Client 3D Deck HTML** — Branded under *your* studio name, zero watermark, Draco 3D orbit, before/after Cycles drag slider, and 1-click PNG snapshots.
- **74 Calibrated PBR Presets + 13 Studio Rigs + Physical Droplets FX + 10 Flagship `.blend` Scenes (v2.1, 10.1 MB)** — Headphones, Perfume, Watch, Pavilion, Alabaster Lamp, Cold Brew Can, Bauhaus Chair, Colombian Emerald Ring, CNC Keyboard, and Italian Espresso Machine.
- **Cross-Platform Headless Runner + Offline CLI (`archrefine.py`)** — Works on macOS, Windows, and Linux with zero Pillow/pip setup.

---

## Engineering Guides
- [How to Export Blender 5.3 Cycles PBR to Three.js WebGL Without White Fallback Textures](https://archrefine.com/guides/blender-cycles-to-webgl-pbr/?ref=github)
- [Zero-Reshoot E-Commerce: Multi-Colorway & Multi-Aspect Batch Rendering in Blender](https://archrefine.com/guides/blender-multi-sku-ecommerce-automation/?ref=github)
- [Free Blender MCP vs Deterministic AI 3D Refinement](https://archrefine.com/guides/blender-mcp-workflow/?ref=github)

## License
Licensed under **GNU General Public License v3.0 or later (`GPL-3.0-or-later`)**. See [LICENSE](./LICENSE) for details.
