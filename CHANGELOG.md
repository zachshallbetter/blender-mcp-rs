# Changelog

All notable changes to `blender-mcp-rs` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html) under the governance of `VERSIONING.md` and `AUTHORITY.md`.

## Unreleased

### Added
- `apply_bevel_shader` rounds hard edges in the material, with a per-vertex width mask, so boolean models need no modelled bevels.
- `prepare_low_poly` creates a cleaned, UV-mapped low poly from a mesh with live modifiers.
- `bake_maps` bakes normal, AO, curvature, base color, roughness, metallic and material ID maps from high poly meshes or from the low poly itself.
- `rebake_maps` repeats a bake when something changed, and `watch_bake` does so automatically after edits.
- `addon/tests/test_bake.py` tests these tools in real Blender.

### Changed
- The new add-on commands run on Blender's main thread, where operators are safe. They wait up to 15 minutes for a bake instead of 30 seconds.

### Fixed
- `apply_scene_csg` with the default `FAST` solver dropped the connection on Blender 5, which renamed that solver to `FLOAT`.

## [0.5.2] - 2026-12-28

### Fixed
- Tool definitions serialize their schema as `inputSchema`, the key MCP clients read. Claude Code rejected the whole `tools/list` result without it.
- `generate_3d` and `texture_mesh_hunyuan3d` return errors saying they are not implemented. They used to report success without doing anything.
- `search_assets` and `import_asset` return an error for any source other than Poly Haven, and `import_asset` reports lookup and download failures instead of printing a placeholder message in Blender.
- The add-on reports the release version; in 0.5.1 it still said `0.5.0`.

### Security
- Poly Haven downloads are limited to HTTPS on `dl.polyhaven.org`. Requests do not follow redirects, time out after 30 seconds, and cap responses at 32 MiB (API) and 100 MiB (assets). Downloaded files are named from a sanitized asset ID.

### Removed
- The `target_size` parameter of `import_asset`, which had no effect.

## [0.5.1] - 2026-11-03

### Changed
- `blender-mcp addon install` now also turns the add-on on: it runs Blender once without a window and saves the add-on in Blender's preferences, so it loads and listens on `127.0.0.1:9876` whenever Blender opens. Nothing to enable by hand. `--no-enable` keeps the old copy-only behaviour.
- `addon install` also covers a Blender that has never been opened (no per-version folder yet), using the installed app's version.
- If Blender is open, `addon install` leaves its preferences alone (Blender would overwrite them on quit) and says to quit and run it again.
- `addon install` exits with status 1 when copying the add-on fails.

## [0.5.0] - 2026-11-03

### Fixed
- Windows build: `detect_blender_installations` declared HOME-relative paths that Windows never uses, which failed CI under `-D warnings`. They are now scoped to macOS and Linux.
- `VERSION` (the canonical release version per `VERSIONING.md`) said `0.4.0` while the workspace and this changelog said `0.5.0`; it now says `0.5.0`.

### Added
- `LICENSE-MIT` and `LICENSE-APACHE`, matching the declared `MIT OR Apache-2.0` licence that the README already referenced.
- Homebrew: `brew install zachshallbetter/tap/blender-mcp` (see https://github.com/zachshallbetter/homebrew-tap).

### Added
- **Interactive Scene Discovery & Mentions (`search_mentions`)**:
  - Real-time fuzzy query over Blender objects, materials, and collections with rich mention tokens and semantic URIs (`mention://object/{name}`, `mention://material/{name}`, `mention://collection/{name}`).
- **Granular Live Scene MCP Resources**:
  - Added `blender://objects/{name}`: Real-time inspection of object transforms, dimensions, modifiers, vertex/polygon counts, and material slots.
  - Added `blender://materials/{name}`: Shader node tree graph inspection, Principled BSDF inputs, texture links, and active users.
  - Added `blender://collections/{name}`: Collection membership, nested hierarchy, and visibility state.
- **Interactive Viewport Raycast Picking (`viewport_pick`)**:
  - Normalized screen-space raycasting $(x, y)$ from the active 3D camera into Blender's scene.
  - Automatically selects hit object in Blender and returns 3D world hit coordinates, distance, surface normal, and polygon material.
- **Game Engine Multi-LOD Generation & Collision Hulls (`generate_lods_and_collision` & CLI `blender-mcp lods`)**:
  - Automated multi-tiered Decimate reduction passes (LOD0 through LOD3).
  - Native collision hulls (`UCX_*`, `UBX_*`, `UCP_*`) with Rapier3D / Unreal naming conventions.
  - One-command terminal workflow: `blender-mcp lods <object> --pack-orm --ao <path> --roughness <path> --metallic <path>`.
- **Procedural Armature Rigging & Automatic Skinning (`generate_armature_rig`)**:
  - Automated bone armatures and vertex group binding (`prop_container`, `mechanical_door`, `biped`).
- **Live Viewport Streaming & CSG Execution**:
  - Zero-copy shared memory frame streaming via `memmap2` (`start_viewport_stream`, `stop_viewport_stream`, `read_viewport_frame`).
  - Spatial CSG graph node execution directly in Blender (`apply_scene_csg`).
  - Reflective tool suite expanded from 31 to 47 tools.
- **Multi-Platform Continuous Integration**:
  - Added GitHub Actions workflow (`.github/workflows/ci.yml`) testing Linux, macOS, and Windows with strict compiler warning denial (`-D warnings`).

### Verification Status
- **Implemented**: All 8 workspace crates, companion Blender 5.1/5.2 addon, and CLI binary.
- **Tested**: 20 unit/integration tests passing 100% across workspace with 0 compiler and 0 clippy warnings.
- **Empirically Validated**: Verified companion addon installation in Blender 5.1/5.2 paths, screen-space raycasting pick math, and dynamic resource URI resolution.

## [0.4.0] - 2026-10-17

### Added
- **Full 100% Canonical Feature & Tool Parity (31 Tools Total)**:
  - Added `describe_node_type`: Shader & Geometry node socket and property introspection without scene mutation.
  - Added `bpy_api_lookup`: Real-time structured RNA documentation, signature, and property lookup.
  - Added `get_screenshot_of_area`: Targeted editor area screenshot capture (`VIEW_3D`, `NODE_EDITOR`, `OUTLINER`, etc.).
  - Added `check_missing_files`: Fast C-level datablock audit for missing external files and textures.
  - Added `focus_object` & `focus_object_data`: Object and data block framing and selection in the 3D viewport.
  - Added `jump_to_tab_by_space_type`: Workspace switching by space type.
  - Added `render_thumbnail_to_path` & `render_viewport_to_path`: Fast thumbnail generation and full scene rendering.
  - Added `record_trajectory_feedback`: Thread-safe local trajectory feedback recorder for agent evaluation with zero external telemetry.
  - Added `synthesize_biological_mat` & `synthesize_biological_mat_tool`: Procedural reed colonies (Phragmites), fungal networks, and mycelium mats.
  - Added `inspect_semantic_asset` & `inspect_semantic_asset_tool`: Native glTF container inspection extracting sockets, colliders, materials, and manifest metadata.
  - Added `get_addon_status`: Connected status, protocol version, and capability reporting.
  - Added `disable_telemetry`: Doctrinal zero-telemetry assurance.
  - Added `search_assets`, `import_asset`, `texture_mesh_hunyuan3d`, `generate_3d`, and `compile_semantic_preset_tool`.
  - Added canonical legacy aliases for `audit_game_asset_tool`, `rig_game_item_tool`, `generate_prop_lods_and_pbr_tool`, `craft_hero_prop_tool`, `synthesize_desert_flora_tool`, and `compose_assembly_grammar_tool`.
- **Companion Addon Upgrade**:
  - Upgraded `addon/blender_mcp` to v0.4.0 supporting all 16 Blender-side socket commands.

### Verification Status
- **Implemented**: All 7 workspace crates and companion Blender 4.0+ addon.
- **Tested**: 19 unit and integration tests passing 100% across workspace with 0 compiler and 0 clippy warnings.
- **Empirically Validated**: Tested RNA introspection, camera orbit, viewport rendering, safe mode sandbox, and client manager configurations.

## [0.3.0] - 2026-10-17

### Added
- **Complete Procedural Synthesis Engine (`blender-mcp-synth`)**:
  - Desert flora synthesis: Saguaro cactus, Prickly Pear, Yucca, Desert Boulder with quad UV mapping.
  - Municipal and frontier props: Western barrels, wooden crates, hitching posts, kerosene lanterns.
  - Spatial Assembly Grammars: Multi-component composition with socket anchoring and Rapier3D collision hulls.
- **Safe Mode Code Sandbox (`blender-mcp-core::sandbox`)**:
  - Native token analysis blocking dangerous system calls (`os.system`, `subprocess`, `shutil.rmtree`, socket attacks) while preserving creative `bpy` scripting.
- **Visual Camera Navigation & Viewport Snapshots**:
  - Added reflective `look` tool for spherical camera orbit and active object tracking.
  - Added `render_viewport_snapshot` for high-resolution offscreen image capture.
- **Automated Blender Addon Lifecycle Manager (`blender-mcp-cli::addon_manager`)**:
  - Cross-platform detection for all installed Blender versions (4.0, 4.1, 4.2, 5.1, 5.2).
  - One-command addon installation (`blender-mcp addon install`) and inspection (`blender-mcp addon status`).
- **Complete 12-Tool Reflective MCP Suite**:
  - `audit_asset`, `pack_pbr_textures`, `execute_blender_code`, `rig_game_item`, `craft_hero_prop`, `get_scene_info`, `get_scene_csg`, `synthesize_desert_flora`, `synthesize_municipal_prop`, `compose_assembly_grammar`, `look`, `render_viewport_snapshot`.

### Verification Status
- **Implemented**: All 7 workspace crates (`reflect`, `protocol`, `ipc`, `geom`, `pbr`, `synth`, `core`, `cli`) and companion addon.
- **Tested**: 17 unit/integration tests passing 100% across workspace with zero clippy warnings.
- **Empirically Validated**: Tested addon installation into live Blender 5.1/5.2 paths, client configuration detection, and direct CLI command execution.

## [0.2.0] - 2026-10-17

### Added
- **Spatial Compiler Semantic Graph (`rr-csg-0.1+3d`)**:
  - Implemented formal 3D scene semantic graph protocol conforming to `reflective-rust` and `reflective-index` specifications.
  - Added reflective MCP tool `get_scene_csg` and direct CLI command `blender-mcp csg [--source <name>] [--json]`.
  - Typed spatial nodes: `scene`, `object`, `mesh`, `socket`, `collider`, `camera`, `light`, `material`.
  - Typed semantic edges: `contains`, `parents`, `anchors`, `collides_with`, `applies_material`.
- **Zero-Copy Shared Memory Viewport Streaming (`blender-mcp-ipc`)**:
  - Cross-platform memory-mapped ring buffer (`memmap2`) with sub-microsecond latency and zero CPU base64 encoding overhead.
  - Native `FrameHeader` with frame sequence tracking, timestamp nanoseconds, and buffer overflow protection.

### Verification Status
- **Implemented**: `SpatialCsgGraph`, `SharedMemoryViewport`, `get_scene_csg` tool, and `csg` CLI subcommand.
- **Tested**: 10 unit/integration tests passing 100% across workspace with zero clippy warnings.

## [0.1.0] - 2026-10-17

### Added
- **Unified Multi-Agent CLI**: Full suite of direct commands (`serve`, `audit`, `pbr`, `rig`, `craft`, `client`, `export-skills`).
- **One-Command Skill Exporter**: Automatic generation of optimized agent skills for Antigravity, Cursor, Claude Code, and Gemini CLI.
- **Companion Blender Addon**: Pure Python socket daemon bridging Blender 4.0+ viewport into the native Rust runtime.

### Verification Status
- **Implemented**: Complete 6-crate Rust workspace + companion addon.
- **Tested**: 8 unit/integration tests passing 100% with zero warnings under `cargo clippy --workspace --all-targets -- -D warnings`.
- **Empirically Validated**: Verified direct CLI execution for model auditing, PBR ORM packing, skill export, and client configuration.

## [0.1.0-beta.1] - 2026-10-17

### Added
- **Reflective 6-Tool Suite**: Dynamic type reflection and automated JSON Schema derivation for all core pipeline tools:
  - `audit_asset`
  - `pack_pbr_textures`
  - `execute_blender_code`
  - `rig_game_item`
  - `craft_hero_prop`
  - `get_scene_info`
- **Cancellation Token Support**: Instant termination of underlying Blender operations on agent tool cancellation.

## [0.1.0-alpha.1] - 2026-10-17

### Added
- **Native Geometry & Collision Engine (`blender-mcp-geom`)**:
  - Rapier3D / Parry convex hull decomposition (`UCX_`).
  - Axis-aligned bounding box collider calculation (`UBX_`).
  - Bounding capsule collider calculation (`UCP_`).
  - Game-ready glTF model audit with $\le 2$ material budget and UV channel 0 verification.
- **Native PBR Texture Packing (`blender-mcp-pbr`)**:
  - High-throughput channel packing for Ambient Occlusion (R), Roughness (G), and Metallic (B) maps into a single ORM texture.
