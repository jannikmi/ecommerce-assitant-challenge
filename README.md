# Agentic E-commerce Assistant

WIP custom Python agentic system to handle customer service inquiries for an e-commerce platform

Disclaimers:
- the current state of the code is NOT production-ready. see `backlog.md` for remaining todos
- the content of this repository has been created with the help of coding agents

## Development Timeline

Detailed timetracking information documenting the development process, including daily activities, breaks, and working hours, can be found in **[worklog.md](./worklog.md)**.

**Summary:**
- **Total working time**: 19:55 hours (net after breaks)

## Architecture

![Architecture Diagram](ARCHITECTURE.svg)

For a comprehensive overview of the system architecture, including component interactions, data flows, and design decisions, see **[ARCHITECTURE.md](./ARCHITECTURE.md)**.

The architecture diagram shows:
- Multi-agent system with OrchestratorAgent and specialized agents
- MCP-based business logic layer
- State management for multi-turn conversations
- Tool coordination and workflow enforcement
- LLM abstraction for easy provider switching

## Priorisation Rationale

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

## How to run the system

Instructions on how to build and run the system.


### Building the Docker Image

Build the Docker image including the :

```bash
docker build -t ecommerce-assistant .
```

### Running with Docker

Run the container with required environment variables:

```bash
docker run -d \
  -p 8000:8000 \
  -e OPENAI_API_KEY=your-api-key-here \
  --name ecommerce-assistant \
  ecommerce-assistant
```

### Running with Docker Compose

For local development, use docker-compose:

1. Create a `.env` file with your environment variables:
   ```
   OPENAI_API_KEY=your-api-key-here
   ```
   
   Note: Other settings (model, temperature, etc.) are handled by the Settings classes in the code and have defaults. They can be overridden via environment variables if needed, but are not required.

2. Start the service:
   ```bash
   docker-compose up -d
   ```

3. View logs:
   ```bash
   docker-compose logs -f
   ```

4. Stop the service:
   ```bash
   docker-compose down
   ```

### Environment Variables

- `OPENAI_API_KEY` (required) - OpenAI API key for LLM access

Other settings are handled by the `Settings` classes in the code (see `src/settings/`) and have sensible defaults.

### Health Check

The container includes a health check endpoint at `/health`. You can verify the service is running:

```bash
curl http://localhost:8000/health
```

The Docker health check automatically monitors this endpoint.

## Docker Testing

The project includes comprehensive Docker container tests to verify containerization behavior.

### Prerequisites

- Docker daemon must be running
- `OPENAI_API_KEY` environment variable set (for API endpoint tests)
- `docker` Python package installed (included in dev dependencies)

### Running Docker Tests

Run all Docker tests:

```bash
pytest tests/docker/ -v
```

Run only direct Docker tests:

```bash
pytest tests/docker/test_docker.py -v
```

Run only Docker Compose tests:

```bash
pytest tests/docker/test_docker_compose.py -v
```

See the test module docstrings for detailed information about what each test verifies.

