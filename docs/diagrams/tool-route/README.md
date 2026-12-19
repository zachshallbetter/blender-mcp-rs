# How a tool call reaches Blender

The MCP client uses stdio. The Rust server sends scene requests through its local IPC client to the companion add-on.

This diagram uses a source-linked model of the implementation. Update the projection when these source paths change.

- [crates/blender-mcp-cli/src/main.rs](../../../crates/blender-mcp-cli/src/main.rs)
- [crates/blender-mcp-core/src/lib.rs](../../../crates/blender-mcp-core/src/lib.rs)
- [crates/blender-mcp-ipc/src/lib.rs](../../../crates/blender-mcp-ipc/src/lib.rs)
- [addon/blender_mcp/__init__.py](../../../addon/blender_mcp/__init__.py)

From the repository root, run [GitHub Next Projections](https://github.com/githubnext/projections) 0.8.0 with an unused output path, then replace the checked-in image.

```sh
projections show -p tool-route --trust --theme dark --fit --max-width 720 --max-height 480 --png /tmp/tool-route.png
```
