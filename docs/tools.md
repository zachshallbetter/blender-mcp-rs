# blender-mcp-rs Tool Reference Catalog

`blender-mcp-rs` registers 52 tool names: 44 distinct tools plus 8 aliases (`*_tool`). This page documents 42 of the 44 (the other two are listed under the last heading as stubs). They fall into Scene Inspection, Viewport & Camera Control, Code Execution, Asset Library Search & Downloader, Geometry & CSG, Game Pipeline & Rigging, Rounded Edges & Baking, and Procedural Synthesis.

---

## 1. Scene Inspection & Diagnostics

### `get_scene_info`
Retrieves the complete scene hierarchy, active collections, selected objects, materials, cameras, and lights.
- **Parameters**: None
- **Returns**: Hierarchical scene graph with transforms, types, visibility, and counts.

### `get_scene_csg`
Extracts the semantic spatial Constructive Solid Geometry (CSG) graph in `rr-csg-0.1+3d` format, including socket anchors (`SOCKET_*`) and collision hulls (`UCX_*`).
- **Parameters**:
  - `source` *(string, optional, default: "active_scene")*: Scene identifier.
- **Returns**: Graph of objects, semantic attributes, bounding boxes, and socket transforms.

### `describe_node_type`
Introspects Blender shader, geometry, or compositor node definitions and sockets.
- **Parameters**:
  - `bl_idname` *(string, required)*: Internal node bl_idname (e.g. `ShaderNodeBsdfPrincipled`).
  - `property_overrides` *(object, optional)*: Specific socket attributes to inspect.

### `bpy_api_lookup`
Performs fuzzy or exact semantic search against Blender's `bpy` Python API documentation and property signatures.
- **Parameters**:
  - `query` *(string, required)*: API symbol, operator, or type to inspect.

### `check_missing_files`
Scans the current `.blend` file for broken image paths, missing external textures, or unlinked libraries.
- **Parameters**: None

### `inspect_semantic_asset` (Alias: `inspect_semantic_asset_tool`)
Inspects a packaged `.glb` container for embedded semantic metadata (`extras.dead_hand`), LOD tiers, material slots, and physics colliders.
- **Parameters**:
  - `file_path` *(string, required)*: Path to `.glb` file.

### `audit_asset` (Alias: `audit_game_asset_tool`)
Inspects a `.glb` asset and reports its geometry and material properties against configured budgets. This is a file-level analysis, not a benchmark of runtime performance in a game engine.
- **Parameters**:
  - `file_path` *(string, required)*: Path to `.glb` file.

### `search_mentions`
Performs fast fuzzy autocomplete search across Blender scene objects, materials, and collections, returning `@mention` tokens and semantic URIs.
- **Parameters**:
  - `query` *(string, optional, default: "")*: Fuzzy search query.
  - `limit` *(integer, optional, default: 30)*: Maximum candidates to return.
- **Returns**: Formatted list of matches with `name`, `kind`, `uri` (`mention://objects/*`), and `description`.

---

## 2. Viewport & Camera Control

### `look`
Positions the viewport camera looking at an object or coordinate using spherical coordinates (azimuth, elevation, distance).
- **Parameters**:
  - `target` *(string, optional, default: "active")*: Object name or "active".
  - `distance` *(float, optional, default: 3.0)*: Distance in meters.
  - `azimuth` *(float, optional, default: 45.0)*: Azimuth angle in degrees.
  - `elevation` *(float, optional, default: 30.0)*: Elevation angle in degrees.

### `render_viewport_snapshot`
Renders an instant high-resolution OpenGL snapshot of the active 3D viewport.
- **Parameters**:
  - `width` *(integer, optional, default: 1080)*: Resolution width.
  - `height` *(integer, optional, default: 1080)*: Resolution height.

### `render_viewport_to_path`
Renders the current 3D viewport directly to a designated file path.
- **Parameters**:
  - `output_path` *(string, required)*: Destination file path.

### `render_thumbnail_to_path`
Renders an anti-aliased studio thumbnail with transparent contact shadow plane.
- **Parameters**:
  - `output_path` *(string, required)*: Destination PNG file path.
  - `max_dimension` *(integer, optional, default: 320)*: Maximum pixel dimension.
  - `samples` *(integer, optional, default: 16)*: Render samples.

### `get_screenshot_of_area`
Captures a screenshot of a specific UI area (e.g. Shader Editor, 3D Viewport, Outliner).
- **Parameters**:
  - `area_type` *(string, optional, default: "VIEW_3D")*: Target space type.
  - `output_path` *(string, optional)*: Destination file path.

### `focus_object`
Frames and focuses an object in the 3D viewport (`view3d.view_selected`).
- **Parameters**:
  - `name` *(string, required)*: Target object name.
  - `allow_edits` *(boolean, optional, default: true)*: Unhide if hidden.

### `focus_object_data`
Focuses and expands object data properties in the Properties workspace.
- **Parameters**:
  - `name` *(string, required)*: Target object name.

### `jump_to_tab_by_space_type`
Switches active Blender workspace to the one containing the requested space type (e.g. `NODE_EDITOR`, `VIEW_3D`).
- **Parameters**:
  - `space_type` *(string, required)*: Space identifier.
### `viewport_pick`
Raycasts normalized screen coordinates $(x, y)$ from the active 3D camera into the scene, selecting the hit object in Blender and returning exact world hit position, distance, surface normal, and polygon material.
- **Parameters**:
  - `x` *(float, required)*: Normalized horizontal screen coordinate (0.0 to 1.0).
  - `y` *(float, required)*: Normalized vertical screen coordinate (0.0 to 1.0).
  - `seq` *(integer, optional, default: 0)*: Client sequence number.
- **Returns**: Hit status, `object_name`, `location: [x, y, z]`, `normal: [nx, ny, nz]`, `distance`, `face_index`, and `material`.

---

## 3. High-Frequency Viewport Streaming (Zero-Copy SHM)

### `start_viewport_stream`
Starts live background viewport rendering into the shared memory ring buffer (`/tmp/blender_mcp_shm_viewport`).
- **Parameters**:
  - `shm_path` *(string, optional, default: "/tmp/blender_mcp_shm_viewport")*: Memory map path.
  - `fps` *(integer, optional, default: 30, max: 60)*: Target frame rate.
  - `capacity` *(integer, optional, default: 16777216)*: Buffer size in bytes.

### `stop_viewport_stream`
Stops live viewport streaming and unmaps the shared memory buffer.
- **Parameters**: None

### `read_viewport_frame`
Reads the latest frame from the shared memory buffer. Read latency depends on the operating system and workload.
- **Parameters**:
  - `shm_path` *(string, optional, default: "/tmp/blender_mcp_shm_viewport")*: Memory map path.
  - `include_base64` *(boolean, optional, default: false)*: Whether to include base64 payload.

---

## 4. Live Spatial CSG & Sockets

### `apply_scene_csg`
Executes live CSG boolean operations or snaps objects to semantic sockets.
- **Parameters**:
  - `operation` *(string, required)*: One of `"union"`, `"difference"`, `"intersect"`, or `"snap_to_socket"`.
  - `target_object` *(string, required)*: Target receiving modifier or anchor.
  - `operand_object` *(string, required)*: Operand object to apply or snap.
  - `socket_name` *(string, optional)*: Socket name on target (e.g. `"SOCKET_grip_primary"`).
  - `solver` *(string, optional, default: "FAST")*: Boolean solver mode (`"FAST"` or `"EXACT"`). Blender 5 calls the fast solver `FLOAT`; `"FAST"` selects it there.

---

## 5. Game Pipeline, Collision & Rigging

### `generate_lods_and_collision`
Generates tiered Levels of Detail (LOD0 through LOD3) via decimation modifiers and creates physics colliders (`UCX_*`).
- **Parameters**:
  - `object_name` *(string, required)*: Target mesh name.
  - `lod_ratios` *(array of floats, optional, default: [1.0, 0.5, 0.25, 0.1])*: Decimation ratios.
  - `collision_type` *(string, optional, default: "convex_hull")*: `"convex_hull"`, `"box"`, or `"none"`.

### `generate_armature_rig`
Generates bone armatures and binds geometry with automatic vertex group skinning.
- **Parameters**:
  - `target_object` *(string, required)*: Target mesh to rig.
  - `rig_template` *(string, optional, default: "prop_container")*: `"prop_container"`, `"mechanical_door"`, or `"biped"`.
  - `bind_mesh` *(boolean, optional, default: true)*: Parent mesh with Armature deform modifier.

### `rig_game_item` (Alias: `rig_game_item_tool`)
Sets up game-ready hierarchy, physics collision hulls, and semantic sockets for items/props.
- **Parameters**:
  - `object_name` *(string, required)*: Object to rig.
  - `collider_type` *(string, optional, default: "convex")*: `"convex"`, `"box"`, or `"capsule"`.
  - `sockets` *(array of strings, optional)*: Semantic socket anchors.

### `pack_pbr_textures` (Alias: `generate_prop_lods_and_pbr_tool`)
Packs Ambient Occlusion (R), Roughness (G), and Metallic (B) maps into a single ORM PNG texture atlas in native Rust.
- **Parameters**:
  - `ao_path` *(string, optional)*: AO map file path.
  - `roughness_path` *(string, optional)*: Roughness map file path.
  - `metallic_path` *(string, optional)*: Metallic map file path.
  - `output_path` *(string, required)*: Destination ORM PNG path.

---

## 6. Live Asset Library & Downloaders

### `search_assets`
Searches the Poly Haven asset library for models, textures, and HDRIs. Other source names are not implemented and return an error. Queries are sent to the Poly Haven API.
- **Parameters**:
  - `source` *(string, required)*: `"polyhaven"` (only implemented source).
  - `query` *(string, optional)*: Search term.
  - `limit` *(integer, optional, default: 20)*: Maximum results.

### `import_asset`
Downloads a Poly Haven asset and imports it into Blender. Other source names are not implemented and return an error. The asset ID is sent to the API, and downloads are written to the operating system's temporary directory before import.
- **Parameters**:
  - `source` *(string, required)*: `"polyhaven"` (only implemented source).
  - `id` *(string, required)*: Poly Haven asset ID. Imports use the 1k asset where available.

---

## 7. Procedural Asset Synthesis

### `craft_hero_prop` (Alias: `craft_hero_prop_tool`)
Synthesizes stylized game-ready hero props following the strict Craftsmanship Doctrine (physical grooves, chamfered rims, 3D studs, ORM materials).
- **Parameters**:
  - `archetype` *(string, required)*: `"western_barrel"`, `"wooden_crate"`, `"lantern"`, `"revolver"`.
  - `output_dir` *(string, optional, default: "./assets")*: Output directory.

### `synthesize_desert_flora` (Alias: `synthesize_desert_flora_tool`)
Procedurally synthesizes stylized desert vegetation (saguaro, prickly pear, barrel cactus, yucca).
- **Parameters**:
  - `species` *(string, required)*: Cactus/flora archetype.
  - `output_path` *(string, required)*: Output `.glb` path.
  - `arms` *(integer, optional, default: 2)*: Branch count.
  - `height` *(float, optional, default: 4.0)*: Height in meters.

### `synthesize_municipal_prop`
Synthesizes modular municipal street furniture and infrastructure.
- **Parameters**:
  - `archetype` *(string, required)*: `"hydrant"`, `"street_lamp"`, `"mailbox"`, `"bench"`.
  - `output_path` *(string, required)*: Output `.glb` path.

### `synthesize_biological_mat` (Alias: `synthesize_biological_mat_tool`)
Synthesizes organic procedural materials with full PBR channel generation.
- **Parameters**:
  - `tissue_type` *(string, required)*: `"cactus_skin"`, `"desert_bark"`, `"weathered_hide"`.
  - `output_path` *(string, required)*: Output texture path.

### `compose_assembly_grammar` (Alias: `compose_assembly_grammar_tool`)
Compiles semantic multi-part assembly grammars into a connected hierarchy.
- **Parameters**:
  - `grammar_json` *(string, required)*: Assembly grammar specification.
  - `output_path` *(string, required)*: Output `.glb` path.

### `compile_semantic_preset_tool`
Compiles an archetype preset directly into a game-ready asset container.
- **Parameters**:
  - `preset_name` *(string, required)*: Archetype identifier.
  - `output_path` *(string, required)*: Output `.glb` path.

---

## 8. Rounded Edges & Baking

These run Cycles inside Blender. [docs/game-pipeline.md](game-pipeline.md#6-rounded-edges-and-baking-without-modelled-bevels) shows them used together. Blender does not respond to input while a bake runs.

### `apply_bevel_shader`
Rounds hard edges in the material's shading without adding geometry, including edges made by live booleans. It adds a Bevel node in front of each BSDF normal and keeps existing normal maps. Materials also used by other objects are copied first. Visible in Cycles only.
- **Parameters**:
  - `object_names` *(array of strings, required)*: Meshes to change.
  - `width_mm` *(float, optional, default: 2.0)*: Edge width in millimetres.
  - `samples` *(integer, optional, default: 8, max: 128)*: Rays per shading point.
  - `mask_attribute` *(string, optional)*: Color or float attribute that scales the width per vertex (0 keeps the edge sharp).
  - `remove` *(boolean, optional, default: false)*: Remove the rounded edges again. Copied materials stay assigned.

### `prepare_low_poly`
Creates a new low poly object from a mesh with its modifiers applied. Merges stray vertices, dissolves flat detail, triangulates n-gons and unwraps by face angle with hard edges on UV island borders. The source keeps its live modifiers. It does not reduce the number of segments in curved surfaces; lower that on the source or its boolean cutters first.
- **Parameters**:
  - `source_object` *(string, required)*: Mesh to copy from.
  - `low_name` *(string, optional)*: Defaults to the source name with `_high` replaced by `_low`.
  - `merge_distance_mm` *(float, optional, default: 0.05)*: Vertex merge distance.
  - `planar_angle_deg` *(float, optional, default: 1.0)*: Faces flatter than this are joined.
  - `unwrap` *(boolean, optional, default: true)*: Create a UV map.

### `bake_maps`
Bakes textures onto a UV-mapped mesh and writes `<low_object>_<map>.png` files. Normal maps are 16-bit, others 8-bit. Objects not involved in the bake do not cast occlusion. Render settings, visibility, selection and materials are restored afterwards.
- **Parameters**:
  - `low_object` *(string, required)*: Mesh that receives the textures.
  - `high_objects` *(array of strings, optional)*: Meshes to bake from. If empty, `Name_low` uses `Name_high`, `Name_high_*` and `Name_high.*`. With no match, the low poly is baked from its own materials.
  - `maps` *(array of strings, optional, default: ["normal", "ao"])*: `normal`, `ao`, `curvature`, `base_color`, `roughness`, `metallic`, `material_id`.
  - `output_dir` *(string, required)*: Output folder. Files with the same names are replaced.
  - `resolution` *(integer, optional, default: 2048)*: 16 to 8192 pixels.
  - `samples` *(integer, optional, default: 64)*: Cycles samples.
  - `margin_px` *(integer, optional, default: 16)*: Padding around UV islands.
  - `cage_extrusion_mm` *(float, optional)*: Ray start distance. Defaults to 1% of the mesh size.
  - `curvature_radius_mm` *(float, optional)*: Width of the edges in the curvature map. Defaults to 1% of the mesh size.
  - `normal_format` *(string, optional, default: "opengl")*: `"opengl"` or `"directx"`.
  - `assign_material` *(boolean, optional, default: false)*: Replace the low poly's materials with one that reads the baked maps.
  - `timeout_secs` *(integer, optional, default: 900)*: How long to wait. Blender finishes the bake even if the wait ends.

### `rebake_maps`
Repeats the last `bake_maps` call for an object, skipping it when geometry, placement and materials are unchanged. The settings are stored on the object and saved with the `.blend` file.
- **Parameters**:
  - `low_object` *(string, required)*: Mesh baked earlier.
  - `force` *(boolean, optional, default: false)*: Bake even if nothing changed.
  - `timeout_secs` *(integer, optional, default: 900)*: How long to wait.

### `watch_bake`
Rebakes automatically about a second after the source meshes or materials are edited. Use a low resolution while watching. Watching ends when Blender closes.
- **Parameters**:
  - `low_object` *(string, required)*: Mesh baked earlier.
  - `enabled` *(boolean, optional, default: true)*: False stops watching.
- **Returns**: Watched objects, with the number of rebakes and the last outcome.

---

## 9. Code Execution & Feedback

### `execute_blender_code`
Executes supplied Python code inside Blender. The server applies a string-pattern denylist, which is not a security sandbox and can be bypassed. Code inherits Blender's filesystem, process, and network permissions. Only use with trusted agents and review code before execution.
- **Parameters**:
  - `code` *(string, required)*: Python code to execute.

### `record_trajectory_feedback`
Records human-in-the-loop and agent trajectory feedback for iterative model learning.
- **Parameters**:
  - `feedback` *(string, required)*: `"accept"`, `"reject"`, `"undo"`, or `"correction"`.
  - `correction_text` *(string, optional)*: Correction description.
  - `step_index` *(integer, optional)*: Execution step number.
  - `user_prompt` *(string, optional)*: Original prompt.

### `get_addon_status`
Queries the live companion addon for version, Blender build, and active capabilities.
- **Parameters**: None

### `disable_telemetry`
Confirms and enforces zero-telemetry policy according to doctrine.
- **Parameters**: None

---

## 10. Stubs

### `generate_3d`
Returns a not-implemented error and creates nothing; use `craft_hero_prop` or `synthesize_desert_flora` for procedural assets.
- **Parameters**:
  - `prompt` *(string, required)*: Text prompt.
  - `name` *(string, optional)*: Name of the generated asset.
  - `provider` *(string, optional, default: "local_procedural")*: `"hunyuan3d"`, `"tripo"` or `"local_procedural"`. Not used yet.

### `texture_mesh_hunyuan3d`
Returns a not-implemented error and does not change the Blender scene.
- **Parameters**:
  - `object_name` *(string, required)*: Object to texture.
  - `text_prompt` *(string, optional)*: Material description.
  - `input_image_url` *(string, optional)*: Reference image URL or path.
