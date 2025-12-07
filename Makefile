.PHONY: help test test-api test-mcp test-root install install-api install-mcp clean clean-api clean-mcp docker-build docker-up docker-down docker-logs lint format demo render-diagram

# Default target
help:
	@echo "Available commands:"
	@echo "  make test          - Run all tests (root + components)"
	@echo "  make test-api      - Run API component tests"
	@echo "  make test-mcp      - Run MCP component tests"
	@echo "  make test-root     - Run root level tests"
	@echo "  make install       - Install dependencies for all components"
	@echo "  make install-api   - Install API component dependencies"
	@echo "  make install-mcp   - Install MCP component dependencies"
	@echo "  make clean         - Clean all build artifacts"
	@echo "  make docker-build  - Build all Docker images"
	@echo "  make docker-up     - Start all services with docker-compose"
	@echo "  make docker-down   - Stop all services"
	@echo "  make docker-logs   - View docker-compose logs"
	@echo "  make demo          - Run demo conversation script (starts system, runs conversation, stops system)"
	@echo "  make lint          - Run linting on all components"
	@echo "  make format        - Format code in all components"
	@echo "  make render-diagram - Render architecture diagram to SVG and PNG"

# Test commands
test: test-root test-api test-mcp
	@echo "✓ All tests completed"

test-root:
	@echo "Running root level tests..."
	@cd . && uv run pytest tests/ -v

test-api:
	@echo "Running API component tests..."
	@$(MAKE) -C ecommerce-assistant-api test

test-mcp:
	@echo "Running MCP component tests..."
	@$(MAKE) -C ecommerce-business-mcp test

# Install commands
install: install-api install-mcp
	@echo "✓ All dependencies installed"

install-api:
	@echo "Installing API component dependencies..."
	@$(MAKE) -C ecommerce-assistant-api install

install-mcp:
	@echo "Installing MCP component dependencies..."
	@$(MAKE) -C ecommerce-business-mcp install

# Clean commands
clean: clean-api clean-mcp
	@echo "Cleaning root level artifacts..."
	@find . -type d -name "__pycache__" -exec rm -r {} + 2>/dev/null || true
	@find . -type f -name "*.pyc" -delete 2>/dev/null || true
	@find . -type d -name ".pytest_cache" -exec rm -r {} + 2>/dev/null || true
	@find . -type d -name ".mypy_cache" -exec rm -r {} + 2>/dev/null || true
	@echo "✓ Clean completed"

clean-api:
	@$(MAKE) -C ecommerce-assistant-api clean

clean-mcp:
	@$(MAKE) -C ecommerce-business-mcp clean

# Docker commands
docker-build:
	@echo "Building Docker images..."
	@docker compose build

docker-up:
	@echo "Starting services with docker-compose..."
	@docker compose up -d

docker-down:
	@echo "Stopping services..."
	@docker compose down

docker-logs:
	@docker compose logs -f

# Demo script
demo:
	@echo "Running demo conversation script..."
	@uv run python scripts/demo_conversation.py

# Lint and format (delegated to components)
lint:
	@echo "Running linters on all components..."
	@$(MAKE) -C ecommerce-assistant-api lint || true
	@$(MAKE) -C ecommerce-business-mcp lint || true

format:
	@echo "Formatting code in all components..."
	@$(MAKE) -C ecommerce-assistant-api format || true
	@$(MAKE) -C ecommerce-business-mcp format || true

# Render architecture diagram
render-diagram:
	@echo "Rendering architecture diagram..."
	@uv run python scripts/render_diagram_simple.py
	@echo "✓ Architecture diagram rendered to ARCHITECTURE.svg and ARCHITECTURE.png"

