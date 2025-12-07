.PHONY: help test install clean run docker-build docker-run docker-clean docker-clean-all lint format trace trace-interact trace-list

# Default target
help:
	@echo "Available commands:"
	@echo "  make test          - Run all tests"
	@echo "  make test-unit     - Run unit tests only"
	@echo "  make test-integration - Run integration tests only"
	@echo "  make test-docker   - Run Docker tests only"
	@echo "  make install       - Install dependencies"
	@echo "  make run           - Run the API server locally"
	@echo "  make clean         - Clean build artifacts"
	@echo "  make docker-build  - Build Docker image"
	@echo "  make docker-run    - Run Docker container"
	@echo "  make docker-clean  - Remove test containers (mcp-server-test-*, api-test-*)"
	@echo "  make docker-clean-all - Remove all stopped containers"
	@echo "  make lint          - Run linter (if configured)"
	@echo "  make format        - Format code (if configured)"
	@echo "  make trace-interact - Create new session, perform interactions, and trace"
	@echo "  make trace-list     - List all available sessions"
	@echo "  make trace SESSION_ID=<id> - Trace a specific session"

# Test commands
test:
	@echo "Running all tests..."
	@uv run pytest tests/ -v

test-unit:
	@echo "Running unit tests..."
	@uv run pytest tests/ -v -m "not integration and not docker"

test-integration:
	@echo "Running integration tests..."
	@uv run pytest tests/ -v -m "integration"

test-docker:
	@echo "Running Docker tests..."
	@uv run pytest tests/ -v -m "docker"

# Install dependencies
install:
	@echo "Installing dependencies..."
	@uv sync --all-groups

# Run server locally
run:
	@echo "Starting API server..."
	@uv run python -m assistant_api.server

# Clean build artifacts
clean:
	@echo "Cleaning build artifacts..."
	@find . -type d -name "__pycache__" -exec rm -r {} + 2>/dev/null || true
	@find . -type f -name "*.pyc" -delete 2>/dev/null || true
	@find . -type d -name ".pytest_cache" -exec rm -r {} + 2>/dev/null || true
	@find . -type d -name ".mypy_cache" -exec rm -r {} + 2>/dev/null || true
	@find . -type d -name ".ruff_cache" -exec rm -r {} + 2>/dev/null || true
	@echo "✓ Clean completed"

# Docker commands
docker-build:
	@echo "Building Docker image..."
	@docker build -t ecommerce-assistant-api -f Dockerfile ..

docker-run:
	@echo "Running Docker container..."
	@docker run -p 8000:8000 \
		-e OPENAI_API_KEY=$${OPENAI_API_KEY} \
		-e MCP_SERVER_URL=$${MCP_SERVER_URL:-http://localhost:3000/mcp} \
		ecommerce-assistant-api

docker-clean:
	@echo "Removing test containers..."
	@for container in $$(docker ps -a --filter "name=mcp-server-test-" --format "{{.ID}}"); do \
		docker rm -f $$container 2>/dev/null || true; \
	done
	@for container in $$(docker ps -a --filter "name=api-test-" --format "{{.ID}}"); do \
		docker rm -f $$container 2>/dev/null || true; \
	done
	@echo "✓ Test containers removed"

docker-clean-all:
	@echo "Removing all stopped containers..."
	@docker container prune -f
	@echo "✓ Stopped containers removed"

# Lint (placeholder - add actual linter if configured)
lint:
	@echo "Linting not configured. Add your linter here (e.g., ruff, pylint)"

# Format (placeholder - add actual formatter if configured)
format:
	@echo "Formatting not configured. Add your formatter here (e.g., black, ruff format)"

# Trace conversation commands
trace-interact:
	@echo "Creating new session, performing interactions, and tracing..."
	@uv run python scripts/trace_conversation.py --interact

trace-list:
	@echo "Listing all available sessions..."
	@uv run python scripts/trace_conversation.py --list

trace:
	@if [ -z "$(SESSION_ID)" ]; then \
		echo "Error: SESSION_ID is required. Usage: make trace SESSION_ID=<session_id>"; \
		exit 1; \
	fi
	@echo "Tracing session: $(SESSION_ID)"
	@uv run python scripts/trace_conversation.py $(SESSION_ID)

