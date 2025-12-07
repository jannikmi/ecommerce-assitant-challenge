---
name: Separate MCP Server Container and Refactor Structure
overview: Separate the MCP business logic server into its own container and refactor the codebase into clean top-level directories (api/, mcp-server/, shared/) with SSE/HTTP transport for container-to-container communication.
todos:
  - id: refactor-folder-structure
    content: Create api/, mcp-server/, shared/ directories and move code from src/ to appropriate locations
    status: pending
  - id: update-imports
    content: Update all import statements across codebase to reflect new folder structure
    status: pending
  - id: update-mcp-sse
    content: Update MCP server (mcp-server/main.py) to use SSE/HTTP transport instead of stdio
    status: pending
  - id: create-mcp-dockerfile
    content: Create Dockerfile for MCP server container (mcp-server/Dockerfile)
    status: pending
  - id: update-tool-registry
    content: Add SSE/HTTP transport support to ToolRegistry in shared/agent_base/tools.py
    status: pending
  - id: update-api-agent
    content: Update order_cancellation_agent.py to connect to MCP server via HTTP instead of stdio
    status: pending
  - id: update-api-dockerfile
    content: Update API Dockerfile to use new folder structure
    status: pending
  - id: update-docker-compose
    content: Add MCP server service to docker-compose.yml and configure networking
    status: pending
  - id: update-tests
    content: Update all test files with new import paths and MCP connection method
    status: pending
  - id: update-docs
    content: Update README.md and other documentation to reflect new architecture
    status: pending
---

# Separate MCP Server Container and Refactor Code Structure

## Overview

This plan separates the MCP business logic server into its own container and refactors the codebase into clean top-level directories for better separation of concerns. The MCP server will use SSE/HTTP transport for container-to-container communication instead of stdio.

## Current State

- MCP server (`src/business/mcp_server.py`) runs as a subprocess via stdio from the API server
- All code is in `src/` with mixed concerns
- Single Docker container runs both API and MCP server
- Connection via `ToolRegistry` using stdio transport

## Target State

- Separate containers: `ecommerce-assistant-api` and `ecommerce-business-mcp`
- Clean folder structure: `api/`, `mcp-server/`, `shared/`
- MCP server exposed via HTTP/SSE on port 8001
- API server connects to MCP server via SSE transport

## Implementation Steps

### 1. Refactor Folder Structure Under `src/`

Reorganize code within `src/` directory:

**Create `src/mcp_server/` directory:**

- Move `src/business/mcp_server.py` → `src/mcp_server/main.py`
- Move `src/business/orders.py` → `src/mcp_server/orders.py`
- Move `src/business/mock_db.py` → `src/mcp_server/mock_db.py`
- Create `src/mcp_server/__init__.py`
- Remove `src/business/` directory after migration

**Keep existing shared directories in `src/`:**

- `src/agent_base/` - Agent framework (used by API)
- `src/schemas/` - Pydantic schemas (used by both API and MCP server)
- `src/settings/` - Settings classes (used by both)
- `src/inference/` - LLM interface (used by API)
- `src/state/` - State management (used by API)
- `src/prompts/` - Prompt templates (used by API)

**Keep `src/api/` and `src/agents/` directories:**

- `src/api/` - FastAPI server code (already exists)
- `src/agents/` - Agent implementations (API-specific, already exists)

**Update imports:**

- Update all import statements across the codebase to reflect new structure
- MCP server imports: `from src.mcp_server.X import Y` or relative imports
- API imports: `from src.api.X import Y` or `from src.agents.X import Y`
- Shared code imports: `from src.schemas.X import Y`, `from src.agent_base.X import Y`, etc.

### 2. Update MCP Server for SSE Transport

**File: `mcp-server/main.py`**

- Update to use FastMCP with SSE transport instead of stdio
- Add HTTP server configuration (port 8001)
- Update lifespan context manager
- Ensure proper async/await handling

**File: `mcp-server/Dockerfile`**

- Create new Dockerfile for MCP server
- Base on Python 3.11-slim
- Copy only `mcp-server/` and `shared/` directories
- Expose port 8001
- Set CMD to run MCP server with SSE transport

### 3. Update API Server for SSE Connection

**File: `shared/agent_base/tools.py`**

- Add support for SSE/HTTP transport in `MCPClientBinding`
- Create new method `register_mcp_server_http()` or update existing to support both stdio and HTTP
- Use `mcp.client.sse` for SSE transport
- Update `ToolRegistry` to handle HTTP-based MCP servers

**File: `api/agents/order_cancellation_agent.py`**

- Update MCP server registration to use HTTP URL instead of stdio command
- Change from: `tool_registry.register_mcp_server(command=sys.executable, args=["-m", "src.business.mcp_server"])`
- To: `tool_registry.register_mcp_server_http(url="http://ecommerce-assistant-mcp:8001")`

**File: `api/Dockerfile`**

- Update Dockerfile to copy `api/` and `shared/` directories
- Remove business logic dependencies

### 4. Update Docker Compose

**File: `docker-compose.yml`**

- Add `ecommerce-assistant-mcp` service
- Configure MCP server to run on port 8001
- Update `ecommerce-assistant` service name to `ecommerce-assistant-api`
- Add network configuration for service communication
- Ensure both services can access shared environment variables

### 5. Update Tests

**Update test files:**

- Update import paths in all test files
- Update MCP server connection in tests to use HTTP/SSE
- Update docker tests to test both containers
- Ensure shared code tests are in appropriate location

### 6. Update Configuration Files

**File: `pyproject.toml`**

- Update if needed for new structure
- Ensure Python path configuration works with new structure

**File: `README.md`**

- Update documentation to reflect new structure
- Update docker-compose instructions
- Document new architecture

## Key Files to Modify

1. **Folder structure creation and moves:**

- Create `api/`, `mcp-server/`, `shared/` directories
- Move files as specified above

2. **MCP Server:**

- `mcp-server/main.py` - Update for SSE transport
- `mcp-server/Dockerfile` - New Dockerfile

3. **API Server:**

- `api/agents/order_cancellation_agent.py` - Update MCP connection
- `api/Dockerfile` - Update to new structure

4. **Shared Code:**

- `shared/agent_base/tools.py` - Add SSE transport support

5. **Infrastructure:**

- `docker-compose.yml` - Add MCP service

6. **Tests:**

- All test files - Update imports and connection methods

## Considerations

- Both containers need access to `shared/` code (via volume mounts or copying in Dockerfile)
- MCP server needs to be accessible from API container (use service name in docker-compose network)
- Health checks for both services
- Environment variable management for both containers
- Import path updates must be comprehensive to avoid runtime errors