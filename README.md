# Agentic E-commerce Assistant

A custom Python agentic system that handles customer service inquiries for an e-commerce platform via natural language. The system uses a multi-agent architecture with an orchestrator and specialized agents to manage order cancellations, tracking, and product information requests.

**Disclaimer**: The code in this repository has been created using coding agents.

**Status**: Work in progress - not production-ready. See [`backlog.md`](./backlog.md) for remaining todos.

## Table of Contents

- [Quick Start](#quick-start)
- [Prerequisites](#prerequisites)
- [Architecture](#architecture)
- [How to Run](#how-to-run)
- [Project Structure](#project-structure)
- [API Usage](#api-usage)
- [Testing](#testing)
- [Design Decisions](#design-decisions)
- [Development Timeline](#development-timeline)

## Quick Start

### Using Docker Compose (Recommended)

1. **Set up environment variables:**
   ```bash
   echo "OPENAI_API_KEY=your-api-key-here" > .env
   ```

2. **Start all services:**
   ```bash
   make docker-up
   # or: docker compose up -d
   ```

3. **Verify the service is running:**
   ```bash
   curl http://localhost:8000/health
   ```

4. **Send a test request:**
   ```bash
   curl -X POST http://localhost:8000/chat \
     -H "Content-Type: application/json" \
     -d '{"session_id": "test-123", "message": "Cancel my order ORD-0001"}'
   ```
   
   Note: `ORD-0001` exists in the mock database and is cancellable (placed 12 hours ago, within the 24-hour cancellation window).

### Using Local Development

See [Local Development](#local-development) section for detailed instructions.

## Prerequisites

- **Python 3.11+** - Required for all components
- **uv** - Python package manager (install from [astral.sh/uv](https://astral.sh/uv))
- **Docker & Docker Compose** - For containerized deployment (optional)
- **OpenAI API Key** - Required for LLM functionality

## Architecture

![Architecture Diagram](ARCHITECTURE.svg)

For a comprehensive overview of the system architecture, including component interactions, data flows, and design decisions, see **[ARCHITECTURE.md](./ARCHITECTURE.md)**.

### Key Components

- **Multi-agent system**: OrchestratorAgent routes requests to specialized agents
- **MCP-based business logic**: Business operations isolated in separate MCP server
- **State management**: In-memory conversation state for multi-turn interactions
- **Tool coordination**: Local tools enforce workflow guarantees and coordinate agents
- **LLM abstraction**: Modular inference service for easy provider switching

## Prioritization Rationale

- Reach a working E2E prototype as early as possible with minimal scope.
- Agility: iterate to improve and extend
- Aim to reach a multi-agent architecture within the time constraints to due justice to the challenge title
- Balance quality improvements with scope extensions


## Design Decisions

This section documents the key design decisions made during the implementation, directly from the project requirements.

### Language and Tooling

- **Python exclusively**: The entire codebase is written in Python
- **Dependency management**: Use `uv` for dependency management
- **Type annotations**: Use clear type annotations everywhere
- **Async implementations**: Use async implementations wherever possible

### API Framework

- **FastAPI**: Use FastAPI for the backend API endpoints
- **Async support**: Leverage FastAPI's async capabilities throughout

### Code Quality and Organization

- **Pydantic validators**: Use Pydantic for input validation and data modeling
- **Pydantic BaseSettings**: Use separate `BusinessSettings` and `LLMSettings` classes for configuration
- **Environment variables**: Use the `environs` library for environment variable management
- **Code organization**: 
  - Store all prompts in a single folder `/src/prompts` with best practices (versioning, etc.)
  - Define all structured output schemas in the folder `/src/schemas`
  - Create reusable minimal but production-grade agent functionality in `/src/agent_base`
- **Prompt design principles**:
  - Do not include details about available tools (names, required parameters) - this information is available through MCP tools
  - Do not include details about current code logic - avoid coupling prompt information with code functionality

### LLM and Inference Service

- **OpenAI Python SDK**: Use the official OpenAI Python SDK
- **Modular inference service**: Create a modular inference service for easily switching between different LLMs
- **LLM interface abstraction**: Use an LLM interface class to switch different models
- **AsyncOpenAI**: Use `AsyncOpenAI` from the official OpenAI SDK
- **Structured output and tool calling**: Use the structured output and tool calling support of the OpenAI APIs directly for stability
- **Model configuration**: Define OpenAI model configuration in a config file:
  ```json
  {
    "model": "gpt-4o-mini",
    "temperature": 0.2,
    "reasoning": {
      "effort": "low"
    }
  }
  ```

### Agent Architecture

- **Build from scratch**: Do not use any third-party agent libraries; build the agents from scratch
- **Pydantic structured outputs**: Use Pydantic for defining the structured output of each agent
- **Structured output design principle**: All critical functionality must be distinguishable in structured output - design schemas to capture all testable behaviors and decisions
- **Single component service**: Use a single component agent service (not separating the different agents into separate microservices)

### Pydantic Schemas

All Pydantic schemas for agents and shared domain models are organized as follows:

- **Agent-specific schemas** (`ecommerce-assistant-api/src/assistant_api/schemas/`):
  - `orchestrator.py` - OrchestratorAgent input and output schemas
  - `order_identification.py` - OrderIdentificationAgent input and output schemas
  - `api.py` - API request/response schemas (ChatRequest, ChatResponse)

- **Shared schemas** (`shared/schemas/`):
  - `order.py` - Order domain models and business logic schemas
  - `context.py` - Context and conversation state schemas
  - `mcp_tools.py` - MCP tool request/response schemas

Each agent has dedicated input and output Pydantic models that define the structured interface for agent communication and testing.

### Business Logic

- **No hardcoded business logic in prompts**: Business logic must not be hardcoded in prompts
- **Deterministic business logic**: Handling the actual business logic must not be left to the probabilistic agent, but rather be handled by deterministic and well-tested code found in `src/business`
- **Pydantic validators**: Use Pydantic validators for business rule enforcement

### External Integrations and MCP

- **MCP for all tool calls**: Use MCP for all tool calls and mocking all external APIs (e.g., for orders)
- **No direct API calls**: All external API calls must go through MCP (no direct API calls in agent code)
- **MCP resources for GET operations**: Use MCP resources for GET-like API calls (e.g., order status, order items, etc.)
- **MCP session handling**: Use MCP with mock logic to mock APIs; use lifespan to ensure session handling

### Data and State Management

- **Mock database state**: Mock the database state by using global variables which can be modified by calling the MCP endpoints
- **State persistence**: It is acceptable when the state is lost after restarting the service

### Additional Implementation Details

- **Fuzzy matching**: Implement `find_order_by_product` with fuzzy matching using the `thefuzz` library (formerly fuzzywuzzy) which uses Levenshtein Distance to calculate differences between sequences
- **Logging**: Implement logging for key events
- **Docker security**: Use multi-stage Docker files with non-root user for security

### Testing Strategy

- **Structured output testing**: For testing functionality, always rely on structured output only - no pattern matching on natural language responses
- **Test structured outputs**: Test structured outputs (Pydantic models, JSON schemas) rather than free-form text to ensure tests are reliable and not dependent on LLM response wording

### Architectural Rationale

**Why Orchestrator + Specialized Agents?**
- **Separation of Concerns**: Orchestrator handles routing, specialized agents handle specific tasks
- **Modularity**: Easy to add new agent types or modify existing ones
- **Testability**: Each agent can be tested independently

**Why Local Tools Instead of MCP?**
- **Workflow Coordination**: Tools need to coordinate multiple agents/services
- **Workflow Guarantees**: Tools enforce correct behavior (auto order identification)
- **Agent Access**: Tools need direct access to agent instances
- **MCP is for Business Logic**: MCP tools handle business operations, not workflow coordination

**Why Automatic Order Identification?**
- **Guarantees Correct Behavior**: System cannot perform operations without proper identification
- **Simplifies Orchestrator**: No need to explain identification workflow in prompts
- **Reduces Errors**: Tools handle prerequisites internally
- **User Requirement**: "System MUST NOT rely on orchestrator making right decisions"

**Why In-Memory State?**
- **Simplicity**: No external dependencies (Redis, database)
- **Acceptable Trade-off**: State loss on restart is acceptable per requirements
- **Easy to Extend**: Can be replaced with persistent storage later

**Why MCP for Business Logic?**
- **Separation**: Business logic isolated in separate service
- **Protocol Standard**: MCP provides standard interface for tools/resources
- **Testability**: MCP server can be tested independently
- **Extensibility**: Easy to add new tools/resources

## How to Run

### Running with Docker Compose (Recommended)

Docker Compose orchestrates both the API service and the MCP server:

1. **Create a `.env` file:**
   ```bash
   echo "OPENAI_API_KEY=your-api-key-here" > .env
   ```
   
   Note: Other settings (model, temperature, etc.) are handled by the Settings classes in the code and have defaults. They can be overridden via environment variables if needed.

2. **Start all services:**
   ```bash
   make docker-up
   # or: docker compose up -d
   ```

3. **View logs:**
   ```bash
   make docker-logs
   # or: docker compose logs -f
   ```

4. **Stop services:**
   ```bash
   make docker-down
   # or: docker compose down
   ```

### Local Development

For development without Docker, you need to run both services separately:

#### 1. Start the MCP Server

```bash
cd ecommerce-business-mcp
uv sync
uv run python -m business_mcp.server
```

The MCP server will start on `http://localhost:3000`.

#### 2. Start the API Server

In a separate terminal:

```bash
cd ecommerce-assistant-api
uv sync
export OPENAI_API_KEY=your-api-key-here
export MCP_SERVER_URL=http://localhost:3000/mcp
make run
# or: uv run python -m assistant_api.server
```

The API server will start on `http://localhost:8000`.

#### Alternative: Use Make Commands

From the project root:

```bash
# Install all dependencies
make install

# Start MCP server (in background or separate terminal)
cd ecommerce-business-mcp && uv run python -m business_mcp.server &

# Start API server
cd ecommerce-assistant-api && make run
```

### Environment Variables

#### Required
- `OPENAI_API_KEY` - OpenAI API key for LLM access

#### Optional
- `MCP_SERVER_URL` - MCP server URL (default: `http://localhost:3000/mcp` for local, `http://mcp-server:3000/mcp` for Docker)
- Other settings are handled by the `Settings` classes (see `ecommerce-assistant-api/src/assistant_api/settings/`) and have sensible defaults

### Health Check

Both services provide health check endpoints:

```bash
# API service
curl http://localhost:8000/health

# MCP server
curl http://localhost:3000/health
```

The Docker health checks automatically monitor these endpoints.

## Project Structure

This is a multi-component project with shared code:

```
ecommerce-assitant-challenge/
├── ecommerce-assistant-api/     # FastAPI service with agent orchestration
│   ├── src/assistant_api/
│   │   ├── agents/              # Agent implementations
│   │   ├── agent_base/          # Reusable agent framework
│   │   ├── inference/           # LLM interface abstraction
│   │   ├── schemas/             # API and agent schemas
│   │   ├── settings/            # Configuration
│   │   ├── state/               # Conversation state management
│   │   └── prompts/             # Agent prompts
│   └── tests/                   # Comprehensive test suite
├── ecommerce-business-mcp/      # MCP server with business logic
│   ├── src/business_mcp/
│   │   ├── orders.py            # Order business logic
│   │   ├── products.py          # Product operations
│   │   └── server.py            # MCP server implementation
│   └── tests/                   # MCP server tests
├── shared/                      # Shared schemas and code
│   └── schemas/                 # Domain models and constants
└── tests/                       # Root-level integration tests
```

For detailed component documentation:
- [API Component README](./ecommerce-assistant-api/README.md)
- [MCP Server README](./ecommerce-business-mcp/README.md)

## API Usage

### Mock Database Orders

The system uses a mock database with the following sample orders for testing:

- **ORD-0001**: user123, pending, 12 hours ago, contains "Wireless Headphones" and "USB-C Charger" - **CANCELLABLE** (within 24h window)
- **ORD-0002**: user123, shipped, 2 days ago, contains "Ergonomic Keyboard" - **NOT CANCELLABLE** (outside 24h window)
- **ORD-0003**: user456, pending, 3 hours ago, contains "Gaming Mouse" - different user
- **ORD-0004**: user123, delivered, 30 hours ago, contains "Smart Watch" - **NOT CANCELLABLE** (outside 24h window)
- **ORD-0005**: user123, cancelled, 5 hours ago, contains "Laptop Stand" - **NOT CANCELLABLE** (already cancelled)

Note: The system uses a hardcoded `user_id` of "user123" for all requests. Orders must be placed within 24 hours to be cancellable.

### Endpoint

**POST** `/chat`

### Request Format

```json
{
  "session_id": "unique-session-id",
  "message": "Cancel my order for Wireless Headphones"
}
```

### Response Format

```json
{
  "response": "I've cancelled your order ORD-0001...",
  "agent": "OrchestratorAgent",
  "tool_calls": [
    {
      "tool": "trigger_order_cancellation",
      "arguments": {"order_id": "ORD-0001"}
    }
  ],
  "handover": null
}
```

### Example Requests

**Order Cancellation:**
```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "user-123",
    "message": "I want to cancel order ORD-0001"
  }'
```

Note: `ORD-0001` is cancellable (placed 12 hours ago). Orders must be within 24 hours to be cancelled.

**Order Tracking:**
```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "user-123",
    "message": "Where is my order for the Wireless Headphones?"
  }'
```

Note: "Wireless Headphones" is in `ORD-0001` (user123). The system will identify the order by product name.

**Product Information:**
```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "user-123",
    "message": "Tell me about the Wireless Headphones"
  }'
```

Note: "Wireless Headphones" exists in the product catalog and is available in `ORD-0001`.

**Multi-turn Conversation:**
```bash
# First message
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "user-123",
    "message": "I bought some Wireless Headphones"
  }'

# Follow-up (uses same session_id)
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "user-123",
    "message": "Cancel that order"
  }'
```

Note: The system maintains conversation context using `session_id`, allowing follow-up messages to reference previous context.

## Testing

### Running Tests

**Run all tests:**
```bash
make test
```

**Run component-specific tests:**
```bash
# API component tests
make test-api
# or: cd ecommerce-assistant-api && uv run pytest tests/ -v

# MCP component tests
make test-mcp
# or: cd ecommerce-business-mcp && uv run pytest tests/ -v

# Root-level tests
make test-root
```

**Run specific test categories:**
```bash
# Unit tests only
cd ecommerce-assistant-api && uv run pytest tests/ -v -m "not integration and not docker"

# Integration tests
cd ecommerce-assistant-api && uv run pytest tests/ -v -m "integration"

# Docker tests
cd ecommerce-assistant-api && uv run pytest tests/ -v -m "docker"
```

### Docker Testing

The project includes comprehensive Docker container tests to verify containerization behavior.

**Prerequisites:**
- Docker daemon must be running
- `OPENAI_API_KEY` environment variable set (for API endpoint tests)

**Run Docker tests:**
```bash
# All Docker tests
uv run pytest tests/docker/ -v

# Specific test files
uv run pytest tests/docker/test_docker.py -v
uv run pytest tests/docker/test_docker_compose.py -v
```

See the test module docstrings for detailed information about what each test verifies.

### Testing Strategy

- **Structured Output Testing**: Tests rely on structured outputs (Pydantic models) rather than natural language pattern matching
- **Unit Tests**: Individual components (agents, tools, business logic)
- **Integration Tests**: Agent interactions, MCP communication
- **E2E Tests**: Full request/response cycles via `/chat` endpoint
- **Docker Tests**: Container behavior and service communication

## Development Timeline

Detailed timetracking information documenting the development process, including daily activities, breaks, and working hours, can be found in **[worklog.md](./worklog.md)**.

**Summary:**
- **Total working time**: 19:55 hours (net after breaks)

## Related Documentation

- **[ARCHITECTURE.md](./ARCHITECTURE.md)** - Comprehensive architecture documentation
- **[initial_scope.md](./initial_scope.md)** - Original requirements and specifications
- **[worklog.md](./worklog.md)** - Development timeline and time tracking
- **[backlog.md](./backlog.md)** - Remaining todos and future improvements
- **[ecommerce-assistant-api/README.md](./ecommerce-assistant-api/README.md)** - API component details
- **[ecommerce-business-mcp/README.md](./ecommerce-business-mcp/README.md)** - MCP server details
