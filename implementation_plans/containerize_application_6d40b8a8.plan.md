---
name: Containerize Application
overview: Create a production-ready Docker containerization setup for the e-commerce assistant application, including a multi-stage Dockerfile, .dockerignore, and optional docker-compose for local development.
todos: []
---

# Containerize E-commerce Assistant Application

## Overview

Containerize the FastAPI application with an optimized, production-ready Docker setup. The application runs as a single container with the FastAPI server and embedded MCP server subprocess.

## Implementation Plan

### 1. Create Dockerfile

Create a multi-stage Dockerfile at the project root:

- **Stage 1 (builder)**: Install `uv` and dependencies
- Use Python 3.11+ slim base image
- Install `uv` package manager
- Copy `pyproject.toml` and `uv.lock`
- Use `uv sync` to install dependencies into a virtual environment

- **Stage 2 (runtime)**: Create optimized production image
- Use Python 3.11+ slim base image
- Copy virtual environment from builder stage
- Create non-root user (`appuser`) for security
- Copy application code (`src/` directory)
- Set working directory
- Expose port 8000
- The runtime image should not include `uv` - only the installed Python packages and application code
- Add health check using `/health` endpoint

### 2. Create .dockerignore

Exclude unnecessary files from Docker build context:

- `__pycache__/`, `*.pyc`, `*.pyo`
- `.git/`, `.gitignore`
- `tests/`, `backlog/`, `development/`
- `*.md` files (except README if needed)
- `.env*` files (environment variables should be passed at runtime)
- IDE files (`.vscode/`, `.idea/`)
- `uv.lock` (optional - can be included for reproducibility)

### 3. Environment Variables

Document required environment variables:

- `OPENAI_API_KEY` (required) - for OpenAI client

Note: Environment variables are handled via `pydantic-settings` in the application code.

4. docker-compose.yml

Create a docker-compose file for local development:

- Define service with build context
- Map port 8000:8000
- Pass environment variables (via `.env` file or direct mapping)
- Set restart policy
- Optional volume mounts for development hot-reload

### 5. Documentation

Update `README.md` with Clear instructions on how to build and run the system:

- Docker build instructions
- Docker run command with environment variables
- docker-compose usage
- Health check endpoint information

## Files to Create/Modify

- **`Dockerfile`** (new): Multi-stage production Dockerfile
- **`.dockerignore`** (new): Exclude unnecessary files from build
- **`docker-compose.yml`** (new, optional): For local development convenience
- **`README.md`** (modify): Add Docker usage instructions

## Key Considerations

- The MCP server runs as a subprocess via stdio, so it operates within the same container
- Use standard Python execution: `python -m src.api.main` or `python -m uvicorn src.api.server:app --host 0.0.0.0 --port 8000` as the entrypoint
- Copy the entire virtual environment from builder stage, ensuring all dependencies are available
- Set `PYTHONPATH` or activate the virtual environment to ensure correct module imports
- Health check should use the existing `/health` endpoint from `src/api/server.py`
- Non-root user improves security but may require permission adjustments if writing to filesystem