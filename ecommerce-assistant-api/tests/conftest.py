"""Pytest configuration and shared fixtures for ecommerce-assistant-api tests.

This module provides fixtures for starting and managing the MCP server during tests using Docker.
"""

import os
import time
import socket
import pytest
import docker
import httpx
from pathlib import Path
from typing import Generator

# Get project root (two levels up from this file)
_current_file = Path(__file__).resolve()
_tests_dir = _current_file.parent
_api_dir = _tests_dir.parent
_project_root = _api_dir.parent
_mcp_dir = _project_root / "ecommerce-business-mcp"


def _get_docker_client():
    """Get Docker client, trying Docker Desktop socket first on macOS."""
    if os.name == 'posix':
        docker_desktop_socket = Path.home() / ".docker" / "run" / "docker.sock"
        if docker_desktop_socket.exists():
            try:
                return docker.DockerClient(base_url=f"unix://{docker_desktop_socket}")
            except Exception:
                pass
    return docker.from_env()


def _check_docker_available() -> bool:
    """Check if Docker daemon is available."""
    try:
        client = _get_docker_client()
        client.ping()
        client.close()
        return True
    except Exception:
        return False


def _find_free_port() -> int:
    """Find a free port for the MCP server."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        s.listen(1)
        return s.getsockname()[1]


def _cleanup_mcp_server_containers(client: docker.DockerClient, name_pattern: str = "mcp-server-test-") -> None:
    """Clean up any containers matching the MCP server test pattern.
    
    This function finds and removes all containers with names starting with
    the pattern, even if they're not tracked by fixtures. This ensures cleanup
    of containers from interrupted test runs.
    
    Args:
        client: Docker client instance
        name_pattern: Container name prefix to match
    """
    try:
        # Get all containers (including stopped ones)
        # Docker name filter may not work with partial matches, so we'll check manually
        all_containers = client.containers.list(all=True)
        for container in all_containers:
            # Check if container name starts with the pattern
            # Container names in Docker API include leading slash, so check both
            container_name = container.name.lstrip("/")
            if container_name.startswith(name_pattern):
                try:
                    # Stop if running
                    container.reload()
                    if container.status == "running":
                        container.stop(timeout=5)
                    # Remove container (force=True removes even if running)
                    container.remove(force=True)
                except (docker.errors.NotFound, docker.errors.APIError):
                    # Container already removed or doesn't exist - ignore
                    pass
                except Exception:
                    # Other errors - continue cleanup for other containers
                    pass
    except Exception:
        # Ignore errors during cleanup to avoid masking test failures
        pass


@pytest.fixture(scope="session")
def mcp_server_port() -> int:
    """Get a free port for the MCP server."""
    return _find_free_port()


@pytest.fixture(scope="session")
def mcp_server_container(mcp_server_port: int) -> Generator[docker.models.containers.Container, None, None]:
    """Start the MCP server in a Docker container for testing.
    
    This fixture builds and starts the MCP server container, waits for it to be ready,
    and automatically stops and removes it when tests complete.
    
    Yields:
        docker.models.containers.Container: The running MCP server container
    """
    if not _check_docker_available():
        pytest.skip("Docker daemon not available. Make sure Docker Desktop is running.")
    
    client = _get_docker_client()
    container = None
    
    try:
        # Build the Docker image from project root with dockerfile in MCP directory
        image, _ = client.images.build(
            path=str(_project_root),
            dockerfile=str(_mcp_dir.relative_to(_project_root) / "Dockerfile"),
            tag="ecommerce-business-mcp-test",
            rm=True
        )
        
        # Start the container
        container = client.containers.run(
            image.id,
            detach=True,
            ports={3000: mcp_server_port},
            environment={
                "MCP_PORT": "3000",
                "MCP_HOST": "0.0.0.0"
            },
            remove=False,
            name=f"mcp-server-test-{mcp_server_port}"
        )
        
        # Wait for server to be ready
        max_attempts = 30
        for attempt in range(max_attempts):
            try:
                response = httpx.get(f"http://127.0.0.1:{mcp_server_port}/health", timeout=1.0)
                if response.status_code == 200:
                    break
            except (httpx.RequestError, httpx.TimeoutException):
                if attempt < max_attempts - 1:
                    time.sleep(0.5)
                else:
                    # Get container logs for debugging
                    logs = container.logs().decode() if container else "No container"
                    raise RuntimeError(
                        f"MCP server failed to start after {max_attempts} attempts. "
                        f"Container logs: {logs}"
                    )
        
        yield container
        
    finally:
        # Cleanup: stop and remove container
        if container:
            try:
                container.reload()
                if container.status == "running":
                    container.stop(timeout=5)
            except (docker.errors.NotFound, docker.errors.APIError):
                # Container already removed - try to find and clean up by name
                pass
            except Exception:
                pass
            
            try:
                container.remove(force=True)
            except (docker.errors.NotFound, docker.errors.APIError):
                # Container already removed - ignore
                pass
            except Exception:
                # If container object is invalid, try to find and clean up by name
                try:
                    _cleanup_mcp_server_containers(client, f"mcp-server-test-{mcp_server_port}")
                except Exception:
                    pass
        
        # Also clean up any other leftover containers with the pattern
        try:
            _cleanup_mcp_server_containers(client)
        except Exception:
            pass
        
        if client:
            try:
                client.close()
            except Exception:
                pass


@pytest.fixture(scope="session")
def mcp_server_url(mcp_server_container: docker.models.containers.Container, mcp_server_port: int) -> str:
    """Get the MCP server URL for tests.
    
    Args:
        mcp_server_container: The MCP server container (ensures server is running)
        mcp_server_port: The port the server is running on
        
    Returns:
        str: The MCP server URL (e.g., "http://127.0.0.1:3001/mcp")
    """
    return f"http://127.0.0.1:{mcp_server_port}/mcp"


@pytest.fixture(autouse=True)
def set_mcp_server_url(mcp_server_url: str, monkeypatch: pytest.MonkeyPatch):
    """Automatically set MCP_SERVER_URL environment variable for all tests.
    
    This ensures all tests use the test MCP server instead of requiring
    it to be set manually.
    """
    monkeypatch.setenv("MCP_SERVER_URL", mcp_server_url)


@pytest.fixture(scope="session", autouse=True)
def cleanup_leftover_containers():
    """Clean up any leftover MCP server test containers at the end of the test session.
    
    This ensures containers from interrupted test runs are cleaned up.
    """
    yield
    
    # Cleanup after all tests complete
    try:
        if _check_docker_available():
            client = _get_docker_client()
            try:
                _cleanup_mcp_server_containers(client)
            finally:
                client.close()
    except Exception:
        # Ignore errors during cleanup
        pass
