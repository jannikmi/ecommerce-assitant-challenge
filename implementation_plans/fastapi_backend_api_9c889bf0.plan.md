---
name: FastAPI Backend API
overview: Create a FastAPI HTTP server with a POST /chat endpoint that accepts user messages, routes to agents, and returns formatted responses with tool calls and agent information.
todos:
  - id: create_api_schemas
    content: Create src/schemas/api.py with ChatRequest and ChatResponse Pydantic models matching the API specification
    status: pending
  - id: create_fastapi_app
    content: Replace src/api/server.py with FastAPI application, including dependency injection for LLM and agent creation
    status: pending
  - id: implement_chat_endpoint
    content: Implement POST /chat endpoint that routes to OrderCancellationAgent and transforms AgentResponse to ChatResponse
    status: pending
  - id: add_error_handling
    content: Add comprehensive error handling for invalid requests, agent errors, and LLM errors
    status: pending
  - id: create_entry_point
    content: Create or update application entry point to run the FastAPI server with uvicorn
    status: pending
---

# FastAPI Backend API Implementation

## Overview

Create a FastAPI HTTP server that exposes a POST /chat endpoint for handling customer service inquiries. The endpoint will accept user messages, route them to the appropriate agent (starting with direct routing to OrderCancellationAgent), and return formatted responses.

## Implementation Plan

### 1. Create API Request/Response Schemas

**File**: `src/schemas/api.py` (new file)

Create Pydantic models for:

- `ChatRequest`: `{ "session_id": str, "message": str }`
- `ChatResponse`: `{ "response": str, "agent": str, "tool_calls": List[Dict], "handover": Optional[str] }`

The `tool_calls` format should match: `{ "tool": str, "input": Dict, "result": Any }`

### 2. Create FastAPI Application

**File**: `src/api/server.py` (replace existing MCP server file)

The current `src/api/server.py` contains an MCP server implementation. Replace it with:

- FastAPI app instance with lifespan context manager
- App state to store global agent instance and LLM client
- Lifespan startup: Initialize LLM client (OpenAIClient) and create agent instance once
- Lifespan shutdown: Cleanup if needed (agent and LLM client are stateless, but MCP connections may need cleanup)
- POST /chat endpoint handler that uses the global agent from app state
- Error handling middleware
- Health check endpoint (optional but recommended)

### 3. Implement Chat Endpoint Logic

**Key components**:

- Extract `session_id` and `message` from request
- Retrieve global agent instance from `request.app.state.agent` (created in lifespan)
- Call `agent.run(session_id, message)`
- Transform `AgentResponse` to `ChatResponse`:
  - Extract user-facing message from structured output (use `response_data.message` from OrderCancellationResponse)
  - Format tool_calls to match API spec
  - Set agent name
  - Set handover to None for now (or "OrderCancellationAgent" if needed)
- Handle exceptions and return appropriate error responses

### 4. Agent Initialization (Lifespan)

**Initialization in lifespan startup**:

- Create `LLMSettings()` instance
- Create `OpenAIClient(settings)` instance
- Call `create_order_cancellation_agent(llm)` to create the agent
- Store in `app.state.agent` for reuse across all requests

**Implementation details**:

- Use `@asynccontextmanager` or `lifespan` parameter in FastAPI constructor
- Store agent instance in `app.state.agent`
- Initialize in startup: Create `OpenAIClient` with `LLMSettings()`, then call `create_order_cancellation_agent(llm)`
- Access agent in endpoint via `request.app.state.agent`

### 5. Response Formatting

Transform `AgentResponse` to match the required API format:

- `response`: Extract from `response_data.message` (OrderCancellationResponse.message)
- `agent`: Use `agent_response.agent_name`
- `tool_calls`: Map from `agent_response.tool_calls` format to API format
- `handover`: Set to None or a simple string for now

### 6. Error Handling

Handle:

- Invalid request format (422)
- Agent execution errors (500)
- LLM errors (500)
- Tool execution errors (should be handled by agent, but log appropriately)

### 7. Update Application Entry Point

**File**: Create or update entry point (e.g., `src/api/main.py` or update existing)

Ensure the FastAPI app can be run with uvicorn:

```python
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.api.server:app", host="0.0.0.0", port=8000)
```

## Files to Modify/Create

1. **Create**: `src/schemas/api.py` - Request/response models
2. **Replace**: `src/api/server.py` - FastAPI application and endpoint
3. **Create/Update**: Entry point script or update pyproject.toml scripts section

## Dependencies

All required dependencies are already in `pyproject.toml`:

- `fastapi>=0.123.10`
- `uvicorn>=0.38.0`

## Notes

- The current `src/api/server.py` is an MCP server. This will be replaced with the FastAPI server.
- For now, routing is direct to OrderCancellationAgent. An orchestrator can be added later.
- The response message comes from the agent's structured output (`OrderCancellationResponse.message`).
- Tool calls are already logged by the agent in the correct format, just need to map them to the API response.
- Session state is managed by the agent's `InMemoryStateStore`, so no additional state management needed in the API layer.