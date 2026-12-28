# blender-mcp-rs Architecture & System Doctrine

`blender-mcp-rs` is an asynchronous Rust MCP server for Blender. This page describes its two channels to Blender.

---

## 1. Dual-Transport IPC Architecture

Image payloads would bloat the JSON channel, so viewport pixels use a separate shared-memory path.

`blender-mcp-rs` decouples the **Control Plane** from the **Data Plane**:

```
┌────────────────────────┐                    ┌────────────────────────┐
│     AI Agent Host      │                    │     blender-mcp-rs     │
│  (Claude, Antigravity) │◄─── Stdio JSON ───►│      Native Daemon     │
└────────────────────────┘                    └───────────┬────────────┘
                                                          │
                        ┌─────────────────────────────────┴─────────────────────────────────┐
                        │                                                                   │
           1. Control Plane (TCP)                                     2. Data Plane (SHM Buffer)
                        │                                                                   │
                        ▼                                                                   ▼
       ┌─────────────────────────────────┐                                ┌───────────────────────────────────┐
       │   Command Dispatch & Control    │                                │     Shared Memory Framebuffer     │
       │    (JSON-RPC over localhost)    │                                │    (/tmp/blender_mcp_shm_view)    │
       └────────────────┬────────────────┘                                └─────────────────┬─────────────────┘
                        │                                                                   │
                        ▼                                                                   ▼
       ┌────────────────────────────────────────────────────────────────────────────────────┴────────────────┐
       │                                     Blender Host Instance                                           │
       │                                                                                                     │
       │   • Companion Addon Daemon (bpy)                                                                    │
       │   • Memory-Mapped Ring Buffer Writer                                                                │
       └─────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### Control Plane: Asynchronous TCP
- Handles remote procedure calls (`execute_code`, `apply_scene_csg`, `look`).
- Framed JSON stream to the companion add-on on `127.0.0.1:9876`.

### Data Plane: Zero-Copy Shared Memory Viewport (`SharedMemoryViewport`)
- Uses OS memory-mapped files (`memmap2`) with pre-allocated ring buffer capacity (16MB default).
- Uncompressed raw BGRA/RGBA pixels are written directly into memory by Blender.
- Reader clients read frames from the mapped file; the stream frame rate is capped at 60 FPS.

#### 48-Byte Frame Header Layout (`SHM_MAGIC: 0x4652414D`):
```
Offset  0: [4 bytes]  magic: u32 = 0x4652414D ('FRAM')
Offset  4: [4 bytes]  padding (alignment)
Offset  8: [8 bytes]  sequence: u64
Offset 16: [4 bytes]  width: u32
Offset 20: [4 bytes]  height: u32
Offset 24: [4 bytes]  channels: u32
Offset 28: [4 bytes]  padding (alignment)
Offset 32: [8 bytes]  timestamp_ns: u64
Offset 40: [8 bytes]  data_size: u64
Offset 48: [...]      Raw Pixel Payload
```

---

## 2. Spatial Semantic Graph (`rr-csg-0.1+3d`)

Rather than treating 3D scenes as loose vertex clouds, `blender-mcp-rs` models scenes as structured Constructive Solid Geometry graphs:
- **Root Nodes**: Empty containers defining object origin and orientation.
- **Mesh Nodes**: Geometric representations linked to modular materials.
- **Socket Anchors (`SOCKET_*`)**: Semantic connection points (e.g. `SOCKET_grip_primary`, `SOCKET_muzzle`).
- **Collision Hulls (`UCX_*`)**: Dedicated physics geometry decoupled from visual rendering.

---

## 3. Python Execution and Trust Boundary

`execute_blender_code` runs supplied Python using `exec` inside the Blender process. The Rust server applies a string-pattern denylist before forwarding code, but this is not an AST-based or operating-system sandbox and can be bypassed. Executed code inherits Blender's filesystem, process, and network permissions. Only connect trusted local agents, and review code before execution. The Blender add-on binds to loopback and does not authenticate local clients.
