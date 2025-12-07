# MCP SDK Usage - Official SDK Only

## Critical Information

**This project uses ONLY the official MCP Python SDK.**

- **Official Repository**: https://github.com/modelcontextprotocol/python-sdk
- **Package Name**: `mcp` (PyPI)
- **Current Version**: `mcp[cli]>=1.23.1`
- **Documentation**: https://modelcontextprotocol.github.io/python-sdk/

## FastMCP is Part of the Official SDK

FastMCP (`mcp.server.fastmcp`) is **NOT** a separate library. It is part of the official MCP Python SDK.

**Correct imports:**
```python
# ✅ CORRECT - Official SDK
from mcp.server.fastmcp import FastMCP
from mcp.client.streamable_http import streamablehttp_client
from mcp import ClientSession
```

**Incorrect (do not use):**
```python
# ❌ WRONG - Unofficial library
from fastmcp import FastMCP  # This is NOT the official SDK
```

## What We Use

### Server Side
- `mcp.server.fastmcp.FastMCP` - High-level server framework
- `mcp.server.transport_security.TransportSecuritySettings` - Security configuration
- `mcp.server.fastmcp.run_streamable_http_async()` - Server runner

### Client Side
- `mcp.client.streamable_http.streamablehttp_client` - Streamable HTTP client transport
- `mcp.ClientSession` - MCP client session

## Dependencies

Both components use the official SDK:

**ecommerce-business-mcp/pyproject.toml:**
```toml
dependencies = [
    "mcp[cli]>=1.23.1",  # Official SDK
    ...
]
```

**ecommerce-assistant-api/pyproject.toml:**
```toml
dependencies = [
    "mcp[cli]>=1.23.1",  # Official SDK
    ...
]
```

## Why This Matters

1. **Compatibility**: Official SDK is maintained by the MCP organization and follows the protocol specification
2. **Support**: Official SDK receives updates, bug fixes, and security patches
3. **Stability**: Unofficial implementations may diverge from the specification
4. **Future-proofing**: Official SDK will support new MCP features and protocol versions

## Verification

To verify you're using the official SDK:

```bash
# Check package metadata
uv run python -c "import importlib.metadata; print(importlib.metadata.metadata('mcp')['Home-page'])"
# Should show: https://modelcontextprotocol.io

# Check import path
uv run python -c "import mcp.server.fastmcp; print(mcp.server.fastmcp.__file__)"
# Should show path containing 'mcp' (official SDK package)
```

## References

- **Official MCP Python SDK**: https://github.com/modelcontextprotocol/python-sdk
- **Official Documentation**: https://modelcontextprotocol.github.io/python-sdk/
- **MCP Protocol Specification**: https://modelcontextprotocol.io/specification
- **MCP Organization**: https://github.com/modelcontextprotocol

