# Base image variable
ARG BASE_IMAGE=python:3.11-slim

# Stage 1: Builder - Install dependencies using uv
FROM ${BASE_IMAGE} AS builder

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Set working directory
WORKDIR /app

# Copy dependency files
COPY ecommerce-assistant-api/pyproject.toml ecommerce-assistant-api/uv.lock* ./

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
COPY ecommerce-assistant-api/src/ ./src/

# Set Python path to use the virtual environment
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app/src"

# Change ownership to non-root user
RUN chown -R appuser:appuser /app

# Switch to non-root user
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"

# Run the application
CMD ["python", "-m", "src.assistant_api.main"]

