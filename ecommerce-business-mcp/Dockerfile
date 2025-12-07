# Base image variable
ARG BASE_IMAGE=python:3.11-slim

# Stage 1: Builder - Install dependencies using uv
FROM ${BASE_IMAGE} AS builder

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Set working directory
WORKDIR /app

# Copy dependency files
COPY ecommerce-business-mcp/pyproject.toml ecommerce-business-mcp/uv.lock* ./

# Install dependencies into a virtual environment
RUN uv sync --frozen --no-dev

# Stage 2: Runtime - Production image without uv
FROM ${BASE_IMAGE} AS runtime

# Create non-root user
RUN useradd -m -u 1000 appuser

# Set working directory
WORKDIR /app

# Copy virtual environment from builder stage
COPY --from=builder /app/.venv /app/.venv

# Copy shared code (build context is root directory)
COPY shared/ ./shared/

# Copy application code (from component directory)
COPY ecommerce-business-mcp/src/ ./src/

# Set Python path to use the virtual environment and include shared code
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app/src"

# Change ownership to non-root user
RUN chown -R appuser:appuser /app

# Switch to non-root user
USER appuser

# Expose port for MCP server
EXPOSE 3000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:3000/health')" || exit 1

# Run the MCP server
CMD ["python", "-m", "src.business_mcp.server"]

