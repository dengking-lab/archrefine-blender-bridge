# ArchRefine Blender MCP Server & Local Bridge (Open-Source GPL-3.0)

[![CI](https://github.com/dengking-lab/archrefine-blender-bridge/actions/workflows/ci.yml/badge.svg)](https://github.com/dengking-lab/archrefine-blender-bridge/actions/workflows/ci.yml)
[![Blender 4.2+ / 5.x](https://img.shields.io/badge/Blender-4.2%2B%20%7C%205.x-orange.svg)](https://www.blender.org)
[![MCP stdio Server](https://img.shields.io/badge/MCP-stdio%20JSON--RPC%202.0-8b5cf6.svg)](https://modelcontextprotocol.io)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPL--3.0--or--later-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Live 3D Demos](https://img.shields.io/badge/Live%203D%20Demos-archrefine.com-0071e3.svg)](https://archrefine.com/?ref=github)
[![Free GLB Inspector](https://img.shields.io/badge/Free%20Tool-GLB%20PBR%20Inspector-30d158.svg)](https://archrefine.com/tools/glb-inspector/?ref=github)
[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-dengking-lab-archrefine-blender-bridge-cb30971c/badge.svg)](https://www.tensorblock.co/mcp/servers/github-dengking-lab-archrefine-blender-bridge-cb30971c)


**A zero-dependency open-source Model Context Protocol (MCP) `stdio` server + localhost TCP Blender add-on (`127.0.0.1:9876`) connecting Blender 4.2+ / 5.x to Claude Desktop, Claude Code, Cursor, Antigravity, and any MCP client—while keeping GPL process boundaries 100% clean.**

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

## Architecture (Clean Process Isolation)

```text
MCP Client (Claude Desktop / Claude Code / Cursor / Antigravity)
        │  MCP stdio (JSON-RPC 2.0)
        ▼
  mcp_server.py (archrefine-blender-mcp · zero-dependency Python 3.9+)
        │  Localhost TCP JSON (127.0.0.1:9876, no auth needed)
        ▼
  blender_bridge_addon/ (Blender 4.2+/5.x Extension · main-thread bpy.app.timers)
```

- **Zero external dependencies**: Uses Python's standard library only (`socket`, `json`, `sys`).
- **Thread-safe Blender UI execution**: Every command is queued onto Blender's main UI thread via `bpy.app.timers`, preventing background-thread `bpy.ops` crashes.
- **No API keys or cloud auth**: 100% local on your machine.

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

Add to **Claude Desktop** (`claude_desktop_config.json`), **Cursor** (`.cursor/mcp.json`), or **Antigravity**:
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

#### Optional Environment Variables
| Variable | Default | Description |
| :--- | :--- | :--- |
| `BLENDER_BRIDGE_HOST` | `127.0.0.1` | Host where the Blender bridge add-on is listening |
| `BLENDER_BRIDGE_PORT` | `9876` | TCP port for the Blender bridge add-on |
| `BLENDER_BRIDGE_TIMEOUT` | `10.0` | Socket timeout in seconds |

---

## Exposed MCP Tools (6 Tools)

| MCP Tool | Arguments | Description |
| :--- | :--- | :--- |
| `blender_ping` | *(none)* | Checks live Blender connection, Blender version, active filepath, and object/material/packed-texture counts. |
| `blender_scene_summary` | *(none)* | Returns active render engine, collection hierarchy with counts, camera list, and active scene camera. |
| `blender_set_shading` | `shading`: `"WIREFRAME" \| "SOLID" \| "MATERIAL" \| "RENDERED"` | Switches shading mode across all open 3D Viewports. |
| `blender_set_camera` | `camera`: `string` | Sets a named camera active and switches 3D Viewports into camera view. |
| `blender_save_snapshot` | `filepath`: `string` | Saves a compressed non-destructive `.blend` working copy without modifying your open path. |
| `blender_reload_file` | `filepath`: `string` | Hot-reloads a refined `.blend` file into the active Blender viewport. |

Run the included end-to-end MCP protocol test suite anytime:
```bash
python3 tests/test_mcp_protocol.py
```

---

## Free Blender & WebGL Creator Utilities (Zero Sign-Up)

- **[Online GLB Viewer & PBR Health Inspector](https://archrefine.com/tools/glb-inspector/?ref=github)** — 100% local in your browser (zero uploads). Audit polygon counts, detect untextured white-fallback meshes, toggle clay mode, and snap studio PNGs.
- **[Blender → Three.js Camera & FOV Converter](https://archrefine.com/tools/camera-converter/?ref=github)** — Convert Blender `+Z up` coordinates & mm focal lengths to exact Three.js `+Y up` `PerspectiveCamera` presets.
- **[Free Packed `.blend` Sample (`KŌRO 01` Alabaster Lamp, 1.2 MB)](https://archrefine.com/free-sample/?ref=github)** — Inspect 6 packed 1024px PBR textures with 1:1 Cycles ↔ WebGL parity inside Blender.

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
