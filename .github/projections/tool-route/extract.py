"""Describe the source paths that support the README diagram."""

from projections import result

entities = [
    {
        "id": "client",
        "kind": "interface",
        "label": "MCP client",
        "evidence": [
            {
                "kind": "file",
                "source": "crates/blender-mcp-cli/src/main.rs"
            }
        ]
    },
    {
        "id": "server",
        "kind": "service",
        "label": "Rust MCP server",
        "evidence": [
            {
                "kind": "file",
                "source": "crates/blender-mcp-core/src/lib.rs"
            }
        ]
    },
    {
        "id": "ipc",
        "kind": "transport",
        "label": "Local TCP client",
        "evidence": [
            {
                "kind": "file",
                "source": "crates/blender-mcp-ipc/src/lib.rs"
            }
        ]
    },
    {
        "id": "addon",
        "kind": "application",
        "label": "Blender add-on",
        "evidence": [
            {
                "kind": "file",
                "source": "addon/blender_mcp/__init__.py"
            }
        ]
    }
]

relationships = [
    {
        "id": "client-server",
        "kind": "stdio",
        "from": "client",
        "to": "server"
    },
    {
        "id": "server-ipc",
        "kind": "calls",
        "from": "server",
        "to": "ipc"
    },
    {
        "id": "ipc-addon",
        "kind": "JSON over TCP",
        "from": "ipc",
        "to": "addon"
    }
]

result(schema="dag/v0", entities=entities, relationships=relationships)
