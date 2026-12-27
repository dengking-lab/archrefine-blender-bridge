# AGENTS.md — archrefine-blender-bridge

## Hard Constraints
- Runtime: Pure Python 3.9+ standard library only (`dependencies = []`); never introduce third-party runtime dependencies.
- Process & License Boundary: Keep `mcp_server.py` (stdio MCP) cleanly separated from `blender_bridge_addon/` (Blender GPL-3.0 add-on via localhost TCP `127.0.0.1:9876`).
- MCP stdio Hygiene: Never print logs or debug strings to `stdout` (use `stderr` only).
- Safety: Never commit secrets/tokens and never push to GitHub without explicit user confirmation.

## Verification Before Finishing
1. Run `python3 tests/test_mcp_protocol.py` (must pass all mock-bridge and offline fallback tests).
2. Keep `Dockerfile` non-root (`USER 10001:10001`) with `HEALTHCHECK` and valid `glama.json`.
3. Validate `skills/archrefine-blender-bridge/SKILL.md` with `skill-guard` (target: 100/100, 0 findings).
