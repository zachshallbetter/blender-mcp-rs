---
name: blender-mcp
description: Operate a local Blender MCP server for scene inspection, geometry, asset workflows, and procedural props.
---

# blender-mcp Instructions

Use the `blender-mcp` MCP server tools:
1. `audit_asset`: Inspect a .glb asset and report geometry and material properties.
2. `rig_game_item`: Auto-place semantic sockets (`SOCKET_grip_primary`, `SOCKET_muzzle`) and generate physics colliders (`UCX_`, `UBX_`, `UCP_`).
3. `pack_pbr_textures`: Pack AO, Roughness, and Metallic textures into game-ready ORM maps.
4. `craft_hero_prop`: Procedurally craft hero props conforming to the 7-step Barrel Protocol.
5. `execute_blender_code`: Execute live Python code in Blender.
6. `get_scene_info`: Introspect the real-time Blender scene.

`execute_blender_code` runs Python with Blender's filesystem, process, and network permissions. The server's pattern checks are not a security sandbox. Only use trusted agents and review code before execution.
