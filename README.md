# ArchRefine Blender MCP Server & Interactive 3D App (Open-Source GPL-3.0)

[![CI](https://github.com/dengking-lab/archrefine-blender-bridge/actions/workflows/ci.yml/badge.svg)](https://github.com/dengking-lab/archrefine-blender-bridge/actions/workflows/ci.yml)
[![Blender 4.2+ / 5.x](https://img.shields.io/badge/Blender-4.2%2B%20%7C%205.x-orange.svg)](https://www.blender.org)
[![MCP stdio + MCP App UI](https://img.shields.io/badge/MCP-stdio%20%2B%20Interactive%203D%20App-8b5cf6.svg)](https://modelcontextprotocol.io)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPL--3.0--or--later-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Live 3D Demos](https://img.shields.io/badge/Live%203D%20Demos-archrefine.com-0071e3.svg)](https://archrefine.com/?ref=github)
[![Free GLB Inspector](https://img.shields.io/badge/Free%20Tool-GLB%20PBR%20Inspector-30d158.svg)](https://archrefine.com/tools/glb-inspector/?ref=github)
[![Glama MCP Server](https://glama.ai/mcp/servers/dengking-lab/archrefine-blender-bridge/badge)](https://glama.ai/mcp/servers/dengking-lab/archrefine-blender-bridge)

**A zero-dependency open-source Model Context Protocol (MCP) `stdio` server + interactive MCP App 3D Viewer (`ui://archrefine/studio.html`) + checkpoint/rollback safety layer + localhost TCP Blender add-on (`127.0.0.1:9876`) for Blender 4.2+ / 5.x, Antigravity, Claude Desktop, Claude Code, and Cursor.**

<p align="center">
  <a href="https://archrefine.com/?ref=github">
    <img src="./demo.gif" alt="ArchRefine Studio 5-Vertical Blender 5.3 & Three.js WebGL Showcase" width="840" />
  </a>
</p>

<p align="center">
  <a href="https://archrefine.com/?ref=github"><strong>Live 5-Vertical 3D WebGL Showcase</strong></a> &nbsp;·&nbsp;
  <a href="https://archrefine.com/tools/glb-inspector/?ref=github"><strong>Free GLB PBR Inspector</strong></a> &nbsp;·&nbsp;
  <a href="https://archrefine.com/free-sample/?ref=github"><strong>Free Packed .blend Sample</strong></a> &nbsp;·&nbsp;
  <a href="https://l.creem.io/github"><strong>ArchRefine Pro v1.1.0</strong></a>
</p>

---

## What's New in v1.2.0

- **Interactive MCP App 3D Studio (`ui://archrefine/studio.html`)**: Built on `@modelcontextprotocol/ext-apps` + Three.js. In Antigravity (and SEP-1865 MCP App hosts), calling `blender_glb_audit` renders a **360° draggable WebGL 3D card + PBR Health Score inline in chat**, and `open_3d_studio` opens as a **Side Pane / Sidebar app** with Dark/Light/Blue Hour studio lighting, Clay toggle, HD PNG snapshot, and 1-click Rollback.
- **Pure-Python GLB PBR Health Auditor (`blender_glb_audit`)**: Audits any `.glb` in <5 ms with zero external dependencies—flagging white-fallback Cycles materials, missing `TEXCOORD_0`/normals, missing Draco compression, and bloated WebGL payloads.
- **Safe Checkpoint & Rollback (`blender_checkpoint` / `blender_rollback`)**: Saves labeled, compressed `.blend` checkpoints before risky AI edits so you can roll back in 1 click.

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
  mcp_server.py (archrefine-blender-mcp v1.2.0 · zero-dependency Python 3.9+)
        │  Localhost TCP JSON (127.0.0.1:9876, configurable port, no auth needed)
        ▼
  blender_bridge_addon/ (Blender 4.2+/5.x Extension · main-thread bpy.app.timers)
```

---

## Quick Start (2 Minutes)

### Step 1 — Install the Blender Bridge Add-on (Blender 4.2+ / 5.x)
1. Download **`archrefine_bridge-1.0.0.zip`** from [GitHub Releases](../../releases) or [archrefine.com](https://archrefine.com/downloads/archrefine_bridge-1.0.0.zip).
2. In Blender: **`Edit → Preferences → Extensions → Install from Disk`** → select `archrefine_bridge-1.0.0.zip`.
3. Open the 3D Viewport sidebar (**`N` key** → **`ArchRefine`** tab) and click **Start Live Bridge**.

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
Already running another Blender MCP on port `9876`? Set `BLENDER_BRIDGE_PORT` in `env` (e.g. `"9877"`), or use `blender_glb_audit` and `open_3d_studio` completely standalone without Blender open.

| Environment Variable | Default | Description |
| :--- | :--- | :--- |
| `BLENDER_BRIDGE_HOST` | `127.0.0.1` | Host where the Blender bridge add-on is listening |
| `BLENDER_BRIDGE_PORT` | `9876` | TCP port for the Blender bridge add-on |
| `ARCHREFINE_CHECKPOINT_DIR` | `~/.archrefine_checkpoints` | Directory where compressed checkpoint snapshots are stored |

---

## Exposed MCP Tools (10 Model Tools + Interactive 3D MCP App)

| MCP Tool | Interactive UI | Description |
| :--- | :---: | :--- |
| `open_3d_studio` | Side Pane & Sidebar App | Opens the interactive 3D GLB Viewer, PBR Auditor, and Blender Checkpoint console (`{}` works out of the box). |
| `blender_glb_audit` | Inline 3D Card | Audits any `.glb` for Cycles ↔ WebGL PBR health (<5 ms, zero deps) and renders a 360° preview card inline. |
| `blender_checkpoint` | — | Saves a labeled, compressed `.blend` checkpoint snapshot before risky geometry/material edits. |
| `blender_rollback` | — | Lists or restores any saved checkpoint (or latest) back into the live Blender viewport. |
| `blender_ping` | — | Checks live Blender connection, version, active filepath, and object/material/packed-texture counts. |
| `blender_scene_summary` | — | Returns active render engine, collection hierarchy with counts, camera list, and active camera. |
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

## Optional Commercial Upgrade: ArchRefine Studio Pro v1.1.0

Need deterministic commercial production pipelines on top of this free MCP server? **[ArchRefine Studio Pro v1.1.0](https://l.creem.io/github)** (USD 49 one-time perpetual license — GitHub visitors save **USD 10** with code `WELCOME10`) adds:

- **1-Command CAD / `.glb` → White-Label Client 3D Deck HTML** — Branded under *your* studio name, zero watermark, Draco 3D orbit, before/after Cycles drag slider, and 1-click PNG snapshots.
- **Multi-Colorway × Multi-Aspect E-Commerce Batch Photoshoot Factory** — Auto-render `16:9` Website, `1:1` Amazon/Shopify, `4:5` Instagram, and `9:16` Reels/TikTok frames with portrait-safe framing + interactive download lookbook.
- **54 Calibrated Commercial PBR Presets** — Pure stdlib PNG + NumPy packed textures for 1:1 Cycles ↔ WebGL fidelity (zero Pillow setup).
- **5 Flagship Packed `.blend` Commercial Showcases (6.8 MB)** — `AURA PRO` Headphones, `VELOUR N°5` Fluted Crystal Perfume, `CHRONOS 01` Watch, Waterfront Culture Pavilion (4,479 meshes), and `KŌRO 01` 48-Rib Spanish Alabaster Lamp.
- **Cross-Platform Headless Runner + Offline CLI (`archrefine.py`)** — Works on macOS, Windows, and Linux.

---

## Engineering Guides
- [How to Export Blender 5.3 Cycles PBR to Three.js WebGL Without White Fallback Textures](https://archrefine.com/guides/blender-cycles-to-webgl-pbr/?ref=github)
- [Zero-Reshoot E-Commerce: Multi-Colorway & Multi-Aspect Batch Rendering in Blender](https://archrefine.com/guides/blender-multi-sku-ecommerce-automation/?ref=github)
- [Free Blender MCP vs Deterministic AI 3D Refinement](https://archrefine.com/guides/blender-mcp-workflow/?ref=github)

## License
Licensed under **GNU General Public License v3.0 or later (`GPL-3.0-or-later`)**. See [LICENSE](./LICENSE) for details.
