# E-commerce Assistant Architecture

This document provides a comprehensive overview of the system architecture, including component interactions, data flows, and design decisions.

## System Overview

The e-commerce assistant is a multi-agent system that handles customer service inquiries via natural language. It consists of two main components:

1. **E-commerce Assistant API** - FastAPI service with agent orchestration
2. **E-commerce Business MCP Server** - MCP server providing business logic via streamable HTTP

## Architecture Diagram

![Architecture Diagram](ARCHITECTURE.svg)

> **Note**: If the Mermaid diagram above doesn't render in your markdown viewer, you can generate an image file using one of the provided scripts:
> 
> **Simplest method** (uses online API, requires only `httpx`):
> ```bash
> pip install httpx
> python scripts/render_diagram_simple.py
> ```
> This generates `ARCHITECTURE.svg` and `ARCHITECTURE.png` in the project root.
> 
> **Advanced method** (supports multiple rendering backends):
> ```bash
> # Option 1: Using mermaid-cli (best quality)
> npm install -g @mermaid-js/mermaid-cli
> python scripts/render_architecture_diagram.py --format svg
> 
> # Option 2: Using Playwright (browser-based)
> pip install playwright
> playwright install chromium
> python scripts/render_architecture_diagram.py --format png
> 
> # Option 3: Using mermaid.ink API (no local install needed)
> pip install httpx
> python scripts/render_architecture_diagram.py --format svg
> ```

```mermaid
graph TB
    subgraph Client[Client Layer]
        User[User Client]
    end

    subgraph API[API Layer]
        FastAPI[FastAPI Server]
        ChatEndpoint[chat Endpoint]
    end

    subgraph Agents[Agent Layer]
        Orchestrator[OrchestratorAgent]
        OrderIDAgent[OrderIdentificationAgent]
    end

    subgraph Tools[Orchestrator Tools]
        CancelTool[trigger_order_cancellation]
        TrackingTool[get_order_tracking]
        ProductTool[get_product_information]
    end

    subgraph Infrastructure[Infrastructure]
        RAGService[RAGService]
        StateStore[InMemoryStateStore]
        ToolRegistry[ToolRegistry]
    end

    subgraph LLM[LLM Layer]
        LLMInterface[LLMInterface]
        OpenAIClient[OpenAIClient]
    end

    subgraph MCP[MCP Server]
        MCPServer[MCP Server]
        MCPTools[MCP Tools]
        MCPResources[MCP Resources]
    end

    subgraph Business[Business Logic]
        OrdersModule[orders.py]
        ProductsModule[products.py]
        Settings[settings.py]
    end

    subgraph Data[Data Layer]
        MockDB[Mock Database]
    end

    User -->|HTTP POST| FastAPI
    FastAPI --> ChatEndpoint
    ChatEndpoint -->|session_id, message| Orchestrator

    Orchestrator -->|Calls| CancelTool
    Orchestrator -->|Calls| TrackingTool
    Orchestrator -->|Calls| ProductTool

    CancelTool -->|Calls| OrderIDAgent
    TrackingTool -->|Calls| OrderIDAgent
    ProductTool -->|Calls| RAGService

    CancelTool -->|MCP Tool| MCPServer
    TrackingTool -->|MCP Resource| MCPServer
    OrderIDAgent -->|MCP Tool| MCPServer
    RAGService -->|MCP Tool| MCPServer

    MCPServer --> MCPTools
    MCPServer --> MCPResources
    MCPTools --> OrdersModule
    MCPTools --> ProductsModule
    MCPResources --> OrdersModule
    MCPResources --> ProductsModule

    OrdersModule --> MockDB
    ProductsModule --> MockDB
    OrdersModule --> Settings

    Orchestrator --> StateStore
    OrderIDAgent --> StateStore
    Orchestrator --> ToolRegistry
    OrderIDAgent --> ToolRegistry
    RAGService --> ToolRegistry

    Orchestrator --> LLMInterface
    OrderIDAgent --> LLMInterface
    RAGService --> LLMInterface
    LLMInterface --> OpenAIClient
    OpenAIClient -->|API Calls| OpenAI[OpenAI API]

    ToolRegistry -->|HTTP| MCPServer

    style Orchestrator fill:#e1f5ff
    style OrderIDAgent fill:#e1f5ff
    style MCPServer fill:#fff4e1
    style MockDB fill:#ffe1f5
    style StateStore fill:#e1ffe1
    style LLMInterface fill:#f5e1ff
```

## Component Details

### 1. API Layer

**FastAPI Server** (`ecommerce-assistant-api/src/assistant_api/server.py`)
- Single endpoint: `POST /chat`
- Accepts: `{"session_id": str, "message": str}`
- Returns: `{"response": str, "agent": str, "tool_calls": list, "handover": str}`
- Health check: `GET /health`
- Initializes all agents and services on startup
- Manages application lifespan (startup/shutdown)

### 2. Agent Layer

#### OrchestratorAgent
- **Role**: Main entry point for all user requests
- **Responsibilities**:
  - Classifies user intent (cancellation, tracking, product info, other)
  - Coordinates actions through high-level tools
  - Provides natural language responses
- **Tools**:
  - `trigger_order_cancellation`: Complete cancellation workflow
  - `get_order_tracking`: Order tracking information
  - `get_product_information`: Product information via RAG
- **Key Design**: Tools automatically handle prerequisites (e.g., order identification)

#### OrderIdentificationAgent
- **Role**: Identifies orders from user input
- **Responsibilities**:
  - Validates order ID format (ORD-XXXX)
  - Finds orders by product name (fuzzy matching)
  - Returns structured order identification results
- **Used by**: Orchestrator tools (not directly by users)

### 3. Orchestrator Tools (Local Tools)

These are Python functions registered as local tools (not MCP tools) because they:
- Coordinate multiple agents/services
- Enforce workflow guarantees
- Need access to agent instances

#### trigger_order_cancellation
1. If `order_id` missing → calls `OrderIdentificationAgent`
2. Validates business rules (24-hour window)
3. Calls MCP `cancel_order` tool
4. Returns cancellation result

#### get_order_tracking
1. If `order_id` missing → calls `OrderIdentificationAgent`
2. Accesses MCP resource `order/{order_id}/tracking`
3. Returns tracking information

#### get_product_information
1. Calls `RAGService` with product query
2. Returns product information response

### 4. Infrastructure Services

#### InMemoryStateStore
- **Purpose**: Maintains conversational context across turns
- **Storage**: Dictionary keyed by `session_id`
- **Format**: List of `Message` objects (role, content, tool_calls, timestamp)
- **Lifespan**: Lost on server restart (acceptable per requirements)

#### ToolRegistry
- **Purpose**: Unified interface for tool execution
- **Supports**:
  - MCP tools (via HTTP to MCP server)
  - Local tools (Python functions)
- **Features**:
  - Tool registration and discovery
  - Tool execution with error handling
  - MCP server connection management

#### RAGService
- **Purpose**: Product information retrieval and response generation
- **Flow**:
  1. Calls MCP `get_product_info` tool
  2. Renders prompt with product information
  3. Calls LLM with system prompt + user query
  4. Returns natural language response

### 5. LLM Layer

#### LLMInterface (Protocol)
- Abstract interface for LLM providers
- Methods: `generate_response(messages, response_format, tools, max_tokens)`
- Enables easy swapping of LLM providers

#### OpenAIClient
- Implements `LLMInterface`
- Uses OpenAI Python SDK (`AsyncOpenAI`)
- Features:
  - Structured outputs (Pydantic models)
  - Tool calling
  - Async/await throughout
  - Error handling and retries

### 6. MCP Server (ecommerce-business-mcp)

#### MCP Server
- **Transport**: Streamable HTTP (port 3000)
- **Architecture**: Uses official MCP Python SDK (`mcp.server.fastmcp`)
- **Lifespan**: Manages database connection lifecycle

#### MCP Tools
- `cancel_order`: Cancels an order with business rule validation
- `find_order_by_product`: Finds orders by product name (fuzzy matching)

#### MCP Resources
- `order/{order_id}`: Get order details
- `user/{user_id}/orders`: List user's orders
- `order/{order_id}/tracking`: Get order tracking information

### 7. Business Logic Layer

#### orders.py
- Business rules and validation
- Order cancellation logic (24-hour window)
- Order ID format validation (ORD-XXXX)
- Order state management (active → cancelled)

#### products.py
- Product operations
- Product information retrieval

#### settings.py
- Business policy configuration
- Cancellation period (24 hours)
- Configurable via environment variables

### 8. Data Layer

#### Mock Database
- In-memory storage using global variables
- State lost on restart (acceptable per requirements)
- Provides:
  - Order storage and retrieval
  - Product storage and retrieval
  - User-order relationships

## Data Flow Examples

### Example 1: Order Cancellation with Product Name

```
User: "Cancel my order for Bluetooth headphones"
  ↓
POST /chat {session_id: "abc123", message: "..."}
  ↓
OrchestratorAgent classifies intent: order_cancellation
  ↓
Calls trigger_order_cancellation(product_name="Bluetooth headphones")
  ↓
Tool detects missing order_id → calls OrderIdentificationAgent
  ↓
OrderIdentificationAgent calls MCP find_order_by_product
  ↓
MCP returns order_id: "ORD-1234"
  ↓
Tool validates cancellation eligibility (24-hour window)
  ↓
Tool calls MCP cancel_order(order_id="ORD-1234")
  ↓
MCP validates business rules and updates order state
  ↓
Response flows back through tool → OrchestratorAgent → API
  ↓
User receives: "I've cancelled your order ORD-1234..."
```

### Example 2: Multi-Turn Conversation

```
Turn 1:
User: "Can I return my Bluetooth headphones?"
  ↓
OrchestratorAgent → get_product_information → RAGService
  ↓
Response: "Yes, you can return them within 30 days..."
  ↓
StateStore saves: {session_id: "abc123", messages: [...]}

Turn 2:
User: "Alright, cancel the order for that then."
  ↓
OrchestratorAgent loads conversation history from StateStore
  ↓
Context includes "Bluetooth headphones" from Turn 1
  ↓
trigger_order_cancellation(product_name="Bluetooth headphones")
  ↓
[Same flow as Example 1]
```

## Design Decisions

### Why Orchestrator + Specialized Agents?

- **Separation of Concerns**: Orchestrator handles routing, specialized agents handle specific tasks
- **Modularity**: Easy to add new agent types or modify existing ones
- **Testability**: Each agent can be tested independently

### Why Local Tools Instead of MCP?

- **Workflow Coordination**: Tools need to coordinate multiple agents/services
- **Workflow Guarantees**: Tools enforce correct behavior (auto order identification)
- **Agent Access**: Tools need direct access to agent instances
- **MCP is for Business Logic**: MCP tools handle business operations, not workflow coordination

### Why Automatic Order Identification?

- **Guarantees Correct Behavior**: System cannot perform operations without proper identification
- **Simplifies Orchestrator**: No need to explain identification workflow in prompts
- **Reduces Errors**: Tools handle prerequisites internally
- **User Requirement**: "System MUST NOT rely on orchestrator making right decisions"

### Why In-Memory State?

- **Simplicity**: No external dependencies (Redis, database)
- **Acceptable Trade-off**: State loss on restart is acceptable per requirements
- **Easy to Extend**: Can be replaced with persistent storage later

### Why MCP for Business Logic?

- **Separation**: Business logic isolated in separate service
- **Protocol Standard**: MCP provides standard interface for tools/resources
- **Testability**: MCP server can be tested independently
- **Extensibility**: Easy to add new tools/resources

## Extension Points

### Adding a New Agent

1. Create agent class extending `Agent`
2. Define `AgentSpec` with prompt, schemas, tools
3. Create factory function
4. Register in server startup
5. Add orchestrator tool if needed

### Adding a New LLM Provider

1. Implement `LLMInterface` protocol
2. Create client class (e.g., `AnthropicClient`)
3. Update `LLMSettings` if needed
4. Swap implementation in server startup

### Adding a New Business Operation

1. Add business logic in `ecommerce-business-mcp/src/business_mcp/`
2. Create MCP tool or resource
3. Register in MCP server
4. Add orchestrator tool if needed
5. Update orchestrator prompt

### Adding Persistent State

1. Create new state store implementing same interface
2. Replace `InMemoryStateStore` in agent initialization
3. Add database/Redis connection management

## Testing Strategy

- **Unit Tests**: Individual components (agents, tools, business logic)
- **Integration Tests**: Agent interactions, MCP communication
- **E2E Tests**: Full request/response cycles via `/chat` endpoint
- **Docker Tests**: Container behavior and service communication

## Deployment

- **Docker Compose**: Orchestrates both services
- **API Service**: Port 8000
- **MCP Service**: Port 3000
- **Environment Variables**: `OPENAI_API_KEY`, `MCP_SERVER_URL`, etc.

## Related Documentation

- [README.md](./README.md) - Project overview and setup
- [ecommerce-assistant-api/README.md](./ecommerce-assistant-api/README.md) - API component details
- [ecommerce-business-mcp/README.md](./ecommerce-business-mcp/README.md) - MCP server details
- [ecommerce-business-mcp/MCP_SERVER_ARCHITECTURE.md](./ecommerce-business-mcp/MCP_SERVER_ARCHITECTURE.md) - MCP architecture details
- [initial_scope.md](./initial_scope.md) - Requirements and specifications

