# blender-mcp-rs

**Inspect and edit a running Blender scene from an MCP client.** The Rust server connects to Blender through a local Python add-on. A separate CLI checks and converts game assets.

[![Latest release](https://img.shields.io/github/v/release/zachshallbetter/blender-mcp-rs?label=release&color=4da3ff)](https://github.com/zachshallbetter/blender-mcp-rs/releases/latest) [![citation](https://img.shields.io/badge/citation-CITATION.cff-007ec6)](CITATION.cff) [![CI](https://github.com/zachshallbetter/blender-mcp-rs/actions/workflows/ci.yml/badge.svg)](https://github.com/zachshallbetter/blender-mcp-rs/actions/workflows/ci.yml) <br>
[![license](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-007ec6)](#license) [![workspace](https://img.shields.io/badge/workspace-0.5.2-1bb39c)](Cargo.toml) [![status](https://img.shields.io/badge/status-pre--1.0-4da3ff)](#status-and-limitations)

The server runs over stdio and talks to Blender through a companion add-on that listens on `127.0.0.1:9876` (TCP, JSON). Viewport frames can also be streamed through a memory-mapped file. It is pre-1.0 (workspace version 0.5.2); see [Status and limitations](#status-and-limitations).

[MCP server directory listing](https://mcpservers.org/servers/zachshallbetter/blender-mcp-rs)

## What it does

- **MCP tools** (52 registered names, 8 of them aliases): scene inspection, viewport and camera control, Python execution, Poly Haven asset search and import, CSG and collision-hull generation, LOD and ORM texture packing, rounded-edge shading, texture baking, rigging, and procedural props. See [docs/tools.md](docs/tools.md).
- **MCP resources**: a live viewport page and JSON views of the scene, objects, materials and collections. See [docs/resources.md](docs/resources.md).
- **CLI** (`blender-mcp`): `serve`, `audit` (glTF game-asset audit), `pbr`, `rig`, `craft`, `csg`, `lods`, `client` (register with MCP clients) and `addon` (install the companion add-on).

## How a tool call reaches Blender

The MCP client uses stdio. The Rust server sends scene requests through its local IPC client to the companion add-on.

![How a tool call reaches Blender. The MCP client uses stdio. The Rust server sends scene requests through its local IPC client to the companion add-on.](docs/diagrams/tool-route/overview-dark.png)

[Source and refresh command](docs/diagrams/tool-route/README.md) · [GitHub Next Projections](https://github.com/githubnext/projections)

## Workspace crates

- `blender-mcp-reflect`: tool registry, parameter reflection and JSON Schema derivation.
- `blender-mcp-protocol`: MCP JSON-RPC 2.0 types.
- `blender-mcp-ipc`: TCP client for the add-on and the memory-mapped viewport buffer (`memmap2`).
- `blender-mcp-geom`: glTF audit, convex hulls (`parry3d`) and CSG.
- `blender-mcp-pbr`: ORM texture channel packing.
- `blender-mcp-synth`: procedural asset synthesis.
- `blender-mcp-core`: the server, tool registry and resources.
- `blender-mcp-cli`: the `blender-mcp` binary.

## Documentation

- [Tool reference](docs/tools.md)
- [MCP resources](docs/resources.md)
- [Architecture](docs/architecture.md)
- [Companion add-on](docs/addon.md)
- [Game asset pipeline](docs/game-pipeline.md)
- [Ticket and release board (GitHub Project #41)](https://github.com/users/zachshallbetter/projects/41)

## Quick Start

### Installation

With Homebrew (macOS or Linux; no Rust needed):

```bash
brew tap zachshallbetter/tap
brew trust zachshallbetter/tap   # Homebrew 7 and later
brew install zachshallbetter/tap/blender-mcp
```

Or from source: `cargo install --path crates/blender-mcp-cli` in a clone.

Then install the companion add-on. Quit Blender first: the command copies the add-on into every Blender version it finds and turns it on in Blender's preferences, so it starts with Blender and listens on `127.0.0.1:9876`. There is nothing to enable by hand.

```bash
blender-mcp addon install
```

To set up Blender MCP together with the rest of the [Creative MCP](https://creativemcp.com) series (detects your apps and MCP clients, installs, registers and verifies), use `brew install zachshallbetter/tap/creative-mcp && creative-mcp setup`.

### Register with an MCP client

`blender-mcp client add <client>` writes the MCP entry into the client's config (`blender-mcp client list` shows what it detects):

```bash
# Claude Code
blender-mcp client add claude-code

# Cursor
blender-mcp client add cursor --scope project

# Antigravity
blender-mcp client add antigravity

# Codex
blender-mcp client add codex

# Gemini CLI
blender-mcp client add gemini
```

### Direct asset pipeline

The `audit`, `rig` and `lods` subcommands run without an MCP client (`rig` and `lods` need Blender running with the add-on):

```bash
# Audit a model against game-ready standards
blender-mcp audit assets/model.glb --json

# Rig an object with semantic sockets and a convex collision hull
blender-mcp rig "Revolver" --collider convex --sockets SOCKET_grip_primary,SOCKET_muzzle

# Generate LODs and pack ORM texture maps
blender-mcp lods "Chest" --pack-orm --ao ao.png --roughness rough.png --metallic metal.png
```

## Verify

The checks CI runs on every pull request:

```bash
cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
cargo build --workspace --release
```

The bake tools have their own tests, which run real Blender bakes and are not part of CI:

```bash
uv run --no-project --python 3.13 --with bpy==5.3.1 addon/tests/test_bake.py
```

## Status and limitations

The project is pre-1.0 (workspace version 0.5.2). No benchmark results are published: this
README makes no latency or frame-rate claims, and figures in older versions of the docs were
not measured. [AGENTS.md](AGENTS.md) defines how the project separates
documented, implemented, tested and empirically validated claims.

- The control channel to Blender is TCP on loopback. The MCP server speaks stdio only.
- `generate_3d` and `texture_mesh_hunyuan3d` are not implemented and return an error.
- LODs and collision-hull reduction are done by Blender's Decimate modifier inside the add-on.

## License

Licensed under either of:

- Apache License, Version 2.0 ([LICENSE-APACHE](LICENSE-APACHE))
- MIT license ([LICENSE-MIT](LICENSE-MIT))

at your option.
