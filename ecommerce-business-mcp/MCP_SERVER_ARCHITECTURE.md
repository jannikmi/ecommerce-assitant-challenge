# MCP Server Architecture and Debugging Notes

## Overview

This document explains the architecture decisions and lessons learned from debugging the MCP server implementation, particularly around lifespan management and session manager initialization.

## Official MCP Python SDK

**CRITICAL:** This project uses **ONLY** the official MCP Python SDK:
- **Repository**: https://github.com/modelcontextprotocol/python-sdk
- **Package**: `mcp` (PyPI)
- **FastMCP**: `mcp.server.fastmcp` (part of the official SDK, not a separate library)
- **Dependency**: `mcp[cli]>=1.23.1` in `pyproject.toml`

**DO NOT confuse with:**
- Unofficial "FastMCP" libraries (e.g., https://github.com/jlowin/fastmcp)
- Third-party MCP implementations
- Any other MCP-related packages

All imports use the official SDK:
```python
from mcp.server.fastmcp import FastMCP  # Official SDK
from mcp.client.streamable_http import streamablehttp_client  # Official SDK
```

## Key Architecture Decisions

### 1. Using `run_streamable_http_async()` Instead of `streamable_http_app()`

**Problem:** Initially, we tried to use `streamable_http_app()` and manually manage the lifespan. This caused a "Task group is not initialized" error because:

- `streamable_http_app()` creates its own internal lifespan: `lambda app: self.session_manager.run()`
- This internal lifespan **ignores** the FastMCP lifespan passed to the constructor
- Manually replacing `router.lifespan_context` after app creation doesn't work because Starlette builds the middleware stack early
- The session manager's task group wasn't initialized when requests arrived

**Solution:** Use `run_streamable_http_async()` which:
- Properly uses the FastMCP lifespan (`mcp_lifespan`) for database management
- Handles session manager initialization internally
- Ensures the session manager's task group is initialized before requests are processed

**Code Pattern:**
```python
# ✅ CORRECT: Use run_streamable_http_async()
if __name__ == "__main__":
    async def main():
        await mcp.run_streamable_http_async()
    asyncio.run(main())

# ❌ WRONG: Don't manually create streamable_http_app() and replace lifespan
streamable_app = mcp.streamable_http_app()
streamable_app.router.lifespan_context = custom_lifespan  # Doesn't work!
uvicorn.run(streamable_app, ...)
```

### 2. Host Header Validation for Docker

**Problem:** Docker containers communicate using service names (e.g., `ecommerce-business-mcp:3001`) as hostnames, but the streamable HTTP transport validates Host headers for security.

**Solution:** Configure `TransportSecuritySettings` with `allowed_hosts=['*']` to allow Docker service names:

```python
transport_security = TransportSecuritySettings(
    allowed_hosts=["*"],  # Allow all hosts (safe in Docker internal network)
    enable_dns_rebinding_protection=False,  # Disable for Docker service names
)
```

**Note:** The wildcard `*` is safe in Docker's internal network where services are isolated.

### 3. Lifespan Management

**FastMCP Lifespan (`mcp_lifespan`):**
- Used by `run_streamable_http_async()` for database management
- Runs when FastMCP starts
- Only needs to manage the database - session manager is handled internally

**Important:** The session manager is created lazily and is only available after `streamable_http_app()` is called. However, when using `run_streamable_http_async()`, FastMCP handles this automatically.

### 4. Health Endpoint

**Implementation:** Use FastMCP's `custom_route` decorator:

```python
@mcp.custom_route("/health", methods=["GET"])
async def health_check(request: Request) -> JSONResponse:
    return JSONResponse({"status": "healthy"})
```

This works with both `run_streamable_http_async()` and `streamable_http_app()`.

## Common Pitfalls and Solutions

### Pitfall 1: Trying to Access `session_manager` Before `streamable_http_app()` is Called

**Error:** `RuntimeError: Session manager can only be accessed after calling streamable_http_app()`

**Solution:** Don't try to access `mcp.session_manager` in `mcp_lifespan`. Let `run_streamable_http_async()` handle it.

### Pitfall 2: Replacing Lifespan After App Creation

**Error:** Session manager task group not initialized

**Solution:** Use `run_streamable_http_async()` instead of manually creating the app.

### Pitfall 3: Host Validation in Docker

**Error:** `421 Misdirected Request` with "Invalid Host header" warnings

**Solution:** Configure `TransportSecuritySettings` with appropriate `allowed_hosts`.

## Testing

The Docker Compose tests verify:
1. Services start correctly
2. Health endpoint is accessible
3. MCP protocol communication works
4. Session manager initializes properly

## Important: Official MCP Python SDK

**This project uses the OFFICIAL MCP Python SDK only.**

FastMCP (`mcp.server.fastmcp`) is part of the **official** MCP Python SDK, not a separate library.
The official SDK is maintained at: https://github.com/modelcontextprotocol/python-sdk

**DO NOT confuse this with:**
- Any unofficial "FastMCP" libraries (e.g., https://github.com/jlowin/fastmcp)
- Third-party MCP implementations

**We use:**
- Package: `mcp` (official SDK)
- Import: `from mcp.server.fastmcp import FastMCP`
- Dependency: `mcp[cli]>=1.23.1` in `pyproject.toml`

## Summary

**Key Takeaway:** Always use `run_streamable_http_async()` instead of manually creating `streamable_http_app()` when you need to manage custom resources (like a database) alongside the session manager. This ensures proper lifespan coordination.

**SDK Usage:** This project uses ONLY the official MCP Python SDK. FastMCP is part of the official SDK, not a separate library.

## References

- **Official MCP Python SDK (GitHub)**: https://github.com/modelcontextprotocol/python-sdk
- **Official MCP Python SDK (Documentation)**: https://modelcontextprotocol.github.io/python-sdk/
- **MCP Streamable HTTP Specification**: https://modelcontextprotocol.io/specification/2025-06-18/basic/transports
- **MCP Protocol Specification**: https://modelcontextprotocol.io/specification

**Note:** Do not use any unofficial MCP implementations or third-party FastMCP libraries. Always use the official SDK from the Model Context Protocol organization.

