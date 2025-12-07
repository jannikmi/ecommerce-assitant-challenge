# Ecommerce Assistant API

Standalone API component providing agentic capabilities for e-commerce customer service via natural language.

## Overview

This component provides a FastAPI-based HTTP API that handles customer service inquiries using AI agents. It communicates with the business logic MCP server via streamable HTTP transport.

## Features

- Natural language order cancellation
- Conversational context management
- Tool-based agent execution
- Integration with business logic MCP server

## Setup

### Prerequisites

- Python 3.11+
- uv (for dependency management)
- OpenAI API key

### Installation

```bash
# Install dependencies
uv sync

# Set environment variables
export OPENAI_API_KEY=your-api-key
export MCP_SERVER_URL=http://localhost:3000/mcp

# Run the server
python -m src.assistant_api.main
```

The server will start on `http://0.0.0.0:8000` by default.

## Docker

Build and run with Docker:

```bash
docker build -t ecommerce-assistant-api .
docker run -p 8000:8000 -e OPENAI_API_KEY=your-key -e MCP_SERVER_URL=http://mcp-server:3000/mcp ecommerce-assistant-api
```

## Environment Variables

- `OPENAI_API_KEY`: OpenAI API key (required)
- `MCP_SERVER_URL`: URL of the MCP server (default: `http://localhost:3000/mcp`)

## Development

### Running Tests

```bash
pytest
```

### Project Structure

```
ecommerce-assistant-api/
├── src/
│   └── assistant_api/
│       ├── server.py              # FastAPI server
│       ├── main.py                 # Entry point
│       ├── agents/                 # Agent implementations
│       ├── agent_base/             # Agent framework
│       ├── inference/              # LLM interfaces
│       ├── schemas/                # API schemas
│       ├── settings/               # Configuration
│       ├── state/                  # State management
│       └── prompts/                # Agent prompts
└── tests/
    └── ...
```

## Shared Code

This component uses shared schemas from the `shared/` directory, which is copied into the container during the Docker build process.

