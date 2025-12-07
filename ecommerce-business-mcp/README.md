# Ecommerce Business Logic MCP Server

> **Important:** 
> - See [MCP_SERVER_ARCHITECTURE.md](./MCP_SERVER_ARCHITECTURE.md) for detailed documentation on architecture decisions, common pitfalls, and debugging notes.
> - See [SDK_USAGE.md](./SDK_USAGE.md) for information about using the official MCP Python SDK.

Standalone MCP server component providing business logic for e-commerce operations via streamable HTTP transport.

**Uses Official MCP Python SDK Only**: This project uses exclusively the official MCP Python SDK from [modelcontextprotocol/python-sdk](https://github.com/modelcontextprotocol/python-sdk). FastMCP (`mcp.server.fastmcp`) is part of the official SDK, not a separate library.

## Overview

This component exposes order management tools and resources through the Model Context Protocol (MCP) using streamable HTTP transport. It can be used as a standalone service or integrated with other components via Docker.

**Important:** This project uses **ONLY** the official MCP Python SDK from [modelcontextprotocol/python-sdk](https://github.com/modelcontextprotocol/python-sdk). FastMCP (`mcp.server.fastmcp`) is part of the official SDK, not a separate library.

## Features

- Order cancellation with business rule validation
- Order lookup by product name (fuzzy matching)
- Order resource access by user and order ID
- User order listing

## Setup

### Prerequisites

- Python 3.11+
- uv (for dependency management)

### Installation

```bash
# Install dependencies
uv sync

# Run the server
python -m src.business_mcp.server
```

The server will start on `http://0.0.0.0:3000` by default. You can configure the port and host via environment variables:

- `MCP_PORT`: Server port (default: 3000)
- `MCP_HOST`: Server host (default: 0.0.0.0)

## Docker

Build and run with Docker:

```bash
docker build -t ecommerce-business-mcp .
docker run -p 3000:3000 ecommerce-business-mcp
```

## Development

### Running Tests

```bash
pytest
```

### Project Structure

```
ecommerce-business-mcp/
├── src/
│   └── business_mcp/
│       ├── server.py      # MCP server with streamable HTTP transport
│       ├── orders.py      # Business logic
│       ├── mock_db.py     # Database implementation
│       └── settings.py    # Business settings
└── tests/
    └── ...
```

## Shared Code

This component uses shared schemas from the `shared/` directory, which is copied into the container during the Docker build process.

