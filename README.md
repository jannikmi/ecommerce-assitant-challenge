# Agentic E-commerce Assistant

WIP custom Python agentic system to handle customer service inquiries for an e-commerce platform

Disclaimers:
- the current state of the code is NOT production-ready. see `backlog.md` for remaining todos
- the content of this repository has been created with the help of coding agents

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


- no hardcoded business logic in the prompts
- handling the actual business logic must not be left to the probabilistic agent, but rather be handled by deterministic and well-tested code found in `src/business` check the existing code and change it if necessary
- pydantic validators
- using the environs library for ENV variables
- using pydantic BaseSettings: separate BusinessSettings and LLMSettings
- using FastAPI for defining the backend API endpoints
- using pydantic for defining structured outputs
- LLM interface class to switch different models
- usage of AsyncOpenAI from the official openai SDK
- use tool calling and structured output OpenAI API features directly for stability
- single component agent service (not separating the different agents into separate microservices)
- use MCP with mock logic to mock APIs. lifespan to ensure session handling
- implement find_order_by_product with fuzzy matching: use the thefuzz library (formerly fuzzywuzzy) which uses Levenshtein Distance to calculate differences between sequences. improvement in the backlog
- multi-stage docker files with non root user for security


Why Local Tools Instead of MCP?
Orchestrator tools need to coordinate multiple agents/services
They need access to agent instances and RAGService
They enforce workflow guarantees that can't be expressed in MCP
MCP tools are for business logic; orchestrator tools are for workflow coordination

Why Automatic Order Identification?
Guarantees correct behavior regardless of orchestrator decisions
Simplifies orchestrator prompt (no need to explain identification workflow)
Reduces error cases (tools handle prerequisites internally)
Aligns with user requirement: "system MUST NOT rely on orchestrator making right decisions"



Folder Structure:
- separate prompt
- separate schemas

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

