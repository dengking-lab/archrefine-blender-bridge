# ArchRefine Blender Bridge (Open-Source GPL-3.0)

[![Blender 4.2+ / 5.x](https://img.shields.io/badge/Blender-4.2%2B%20%7C%205.x-orange.svg)](https://www.blender.org)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPL--3.0--or--later-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Live 3D Demos](https://img.shields.io/badge/Live%203D%20Demos-archrefine.com-0071e3.svg)](https://archrefine.com/?ref=github)
[![Free GLB Inspector](https://img.shields.io/badge/Free%20Tool-GLB%20PBR%20Inspector-30d158.svg)](https://archrefine.com/tools/glb-inspector/?ref=github)

**A lightweight, zero-dependency localhost TCP bridge (`127.0.0.1:9876`) connecting Blender 4.2+ / 5.x to AI coding agents (Antigravity, Claude Desktop, Cursor) and external MCP servers—while keeping GPL process boundaries 100% clean.**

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

## Why This Bridge Exists

Raw LLM scripts pasted into Blender routinely fail on real commercial scenes:
- **White fallback materials in Three.js WebGL** — glTF 2.0 ignores Cycles procedural node trees unless textures are baked and packed.
- **Pillow-shaded curved shells** — smooth shading across sharp edges without crease splits + `WeightedNormal`.
- **Thread-unsafe UI crashes** — calling `bpy.ops` from a background socket thread crashes Blender.

This open-source add-on isolates the in-process Blender side into a tiny, auditable 200-line Python extension that queues newline-delimited JSON commands from `127.0.0.1:9876` and executes them safely on Blender's main UI thread via `bpy.app.timers`.

---

## 60-Second Install (Blender 4.2+ / 5.x)

1. Download **`archrefine_bridge-1.0.0.zip`** from the [GitHub Releases](../../releases) or [archrefine.com](https://archrefine.com/downloads/archrefine_bridge-1.0.0.zip) (or zip the `blender_bridge_addon/` folder).
2. In Blender: **`Edit → Preferences → Extensions → Install from Disk`** → select `archrefine_bridge-1.0.0.zip`.
3. Open the 3D Viewport sidebar (**`N` key** → **`ArchRefine`** tab) and click **Start Live Bridge**.
4. Test the live connection in 5 seconds with the included zero-dependency Python client:

```bash
python3 examples/test_bridge.py
```

---

## Supported Localhost JSON-RPC Commands (`127.0.0.1:9876`)

Send one JSON object followed by `\n` over TCP; the bridge replies with a single-line JSON response:

| Command | Description |
| :--- | :--- |
| `{"action": "ping"}` | Returns bridge version, Blender version, object/material counts, and packed texture count. |
| `{"action": "scene_summary"}` | Returns active filepath, render engine, collections, cameras, and active camera. |
| `{"action": "set_shading", "shading": "MATERIAL"}` | Switches all 3D Viewports (`WIREFRAME`, `SOLID`, `MATERIAL`, or `RENDERED`). |
| `{"action": "set_camera", "camera": "Camera"}` | Activates a named camera and switches all 3D Viewports to camera perspective. |
| `{"action": "save_copy", "filepath": "/tmp/snap.blend"}` | Saves a compressed non-destructive snapshot without touching your open file. |
| `{"action": "reload_file", "filepath": "/tmp/refined.blend"}` | Hot-reloads a refined `.blend` file into the active Blender viewport. |

---

## Free Blender & WebGL Creator Utilities (Zero Sign-Up)

Built from our daily Blender 5.3 ↔ Three.js engineering workflow:

- **[Online GLB Viewer & PBR Health Inspector](https://archrefine.com/tools/glb-inspector/?ref=github)** — 100% local in your browser (zero uploads). Audit polygon budgets, detect untextured white-fallback meshes, toggle clay mode, and snap studio PNGs.
- **[Blender → Three.js Camera & FOV Converter](https://archrefine.com/tools/camera-converter/?ref=github)** — Convert Blender `+Z up` coordinates & mm focal lengths to exact Three.js `+Y up` `PerspectiveCamera` presets.
- **[Free Packed `.blend` Sample (`KŌRO 01` Alabaster Lamp, 1.2 MB)](https://archrefine.com/free-sample/?ref=github)** — Inspect 6 packed 1024px PBR textures with 1:1 Cycles ↔ WebGL parity directly inside your own Blender.

---

## Pair With ArchRefine Studio Pro v1.1.0 (Optional Commercial Suite)

Need deterministic commercial pipelines on top of this bridge? **[ArchRefine Studio Pro v1.1.0](https://l.creem.io/github)** (USD 49 one-time perpetual license — GitHub visitors save **USD 10** with code `WELCOME10`) adds:

- **1-Command CAD / `.glb` → White-Label Client 3D Deck HTML** — Branded under *your* studio name, zero watermark, Draco 3D orbit, before/after Cycles drag slider, and 1-click PNG snapshots.
- **Multi-Colorway × Multi-Aspect E-Commerce Batch Photoshoot Factory** — Auto-render `16:9` Website, `1:1` Amazon/Shopify, `4:5` Instagram, and `9:16` Reels/TikTok frames with portrait-safe framing + an interactive download lookbook.
- **54 Calibrated Commercial PBR Presets** — Pure Python stdlib PNG + NumPy packed textures (zero `pip install Pillow` or `bpy` headaches) for 1:1 Cycles ↔ WebGL fidelity.
- **5 Flagship Packed `.blend` Commercial Showcases (6.8 MB)** — `AURA PRO` Headphones, `VELOUR N°5` Fluted Crystal Perfume, `CHRONOS 01` Mechanical Watch, Waterfront Culture Pavilion (4,479 meshes), and `KŌRO 01` 48-Rib Spanish Alabaster Lamp.
- **Cross-Platform Auto-Discovery + Offline CLI (`archrefine.py`)** — Works on macOS, Windows, and Linux with Antigravity, Claude Desktop, Cursor, or standalone terminal.

---

## Engineering Guides
- [How to Export Blender 5.3 Cycles PBR to Three.js WebGL Without White Fallback Textures](https://archrefine.com/guides/blender-cycles-to-webgl-pbr/?ref=github)
- [Zero-Reshoot E-Commerce: Multi-Colorway & Multi-Aspect Batch Rendering in Blender](https://archrefine.com/guides/blender-multi-sku-ecommerce-automation/?ref=github)
- [Free Blender MCP vs Deterministic AI 3D Refinement](https://archrefine.com/guides/blender-mcp-workflow/?ref=github)

## License
Licensed under **GNU General Public License v3.0 or later (`GPL-3.0-or-later`)**. See [LICENSE](./LICENSE) for details.
