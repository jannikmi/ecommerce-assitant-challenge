"""Docker container integration tests for ecommerce-business-mcp.

The tests verify:

1. **Build Process**: Dockerfile builds successfully without errors
2. **Container Startup**: Container starts and runs correctly
3. **Security**: Container runs as non-root user (`appuser`)
4. **Runtime Image**: `uv` is not present in runtime image (only in builder stage)
5. **Python Environment**: Python 3.11+ is available and working
6. **Health Check**: Health endpoint (`/health`) responds correctly
7. **MCP Server Functionality**: MCP server endpoints work in containerized environment
8. **Environment Variables**: Environment variables are correctly passed to container
9. **Health Check Configuration**: Docker health check is properly configured

Note: Docker Compose tests are in a separate module: `test_docker_compose.py`

### Test Structure

- Uses `docker-py` library for Python Docker API access
- Fixtures manage container lifecycle (build, start, stop, cleanup)
- Tests are marked with `@pytest.mark.docker` for selective execution
These tests verify Docker container behavior and require:
- Docker daemon to be running

### Best Practices Followed

- **Container Lifecycle Management**: Proper setup and teardown using pytest fixtures
- **Isolation**: Each test gets a fresh container instance
- **Cleanup**: Containers and images are automatically cleaned up after tests
- **Error Handling**: Tests gracefully skip if Docker is unavailable
- **Port Management**: Automatic port assignment to avoid conflicts
- **Security Verification**: Tests verify non-root user execution
"""

import os
import time
import pytest
import docker
from pathlib import Path
from typing import Generator

# Check if Docker is available
def _check_docker_available():
    """Check if Docker daemon is available and return (available, error_message)."""
    # Try Docker Desktop socket first on macOS (most common case)
    if os.name == 'posix':
        docker_desktop_socket = Path.home() / ".docker" / "run" / "docker.sock"
        if docker_desktop_socket.exists():
            try:
                client = docker.DockerClient(base_url=f"unix://{docker_desktop_socket}")
                client.ping()
                client.close()
                return True, None
            except Exception as e:
                return False, f"Docker daemon not accessible at {docker_desktop_socket}: {e}. Make sure Docker Desktop is running."
    
    # Fallback to docker.from_env() (respects DOCKER_HOST)
    try:
        client = docker.from_env()
        client.ping()
        client.close()
        return True, None
    except Exception as e:
        return False, f"Docker daemon not accessible: {e}. Make sure Docker Desktop is running."

# Check Docker availability at module level - raise error if not available
DOCKER_AVAILABLE, DOCKER_ERROR = _check_docker_available()
if not DOCKER_AVAILABLE:
    raise RuntimeError(DOCKER_ERROR or "Docker daemon not available or not running. Make sure Docker Desktop is running.")

# Project root directory (parent of component directory)
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
COMPONENT_ROOT = Path(__file__).parent.parent.parent


def _get_docker_client():
    """Get Docker client, trying Docker Desktop socket first on macOS."""
    # Try Docker Desktop socket first on macOS
    if os.name == 'posix':
        docker_desktop_socket = Path.home() / ".docker" / "run" / "docker.sock"
        if docker_desktop_socket.exists():
            try:
                return docker.DockerClient(base_url=f"unix://{docker_desktop_socket}")
            except Exception:
                pass
    
    # Fallback to docker.from_env() (respects DOCKER_HOST)
    return docker.from_env()


@pytest.fixture(scope="module")
def docker_client_fixture():
    """Provide Docker client for tests."""
    # Re-check Docker availability in case it became unavailable since import
    available, error_msg = _check_docker_available()
    if not available:
        raise RuntimeError(error_msg or "Docker daemon not available")
    
    client = None
    try:
        client = _get_docker_client()
        client.ping()
        yield client
    except Exception as e:
        raise RuntimeError(f"Failed to connect to Docker: {e}") from e
    finally:
        if client:
            try:
                client.close()
            except Exception:
                pass


@pytest.fixture(scope="module")
def docker_image(docker_client_fixture) -> Generator[str, None, None]:
    """Build Docker image and yield image ID. Clean up after tests."""
    client = docker_client_fixture
    image_tag = "ecommerce-business-mcp-test:latest"
    
    # Build the image from project root (build context)
    # The Dockerfile expects to be run from root with dockerfile path specified
    build_path = str(PROJECT_ROOT)
    dockerfile_path = str(COMPONENT_ROOT / "Dockerfile")
    
    try:
        image, build_logs = client.images.build(
            path=build_path,
            dockerfile=dockerfile_path,
            tag=image_tag,
            rm=True,  # Remove intermediate containers
            forcerm=True,  # Force remove intermediate images
        )
        yield image_tag
    finally:
        # Cleanup: remove the test image
        try:
            client.images.remove(image_tag, force=True)
        except Exception:
            pass  # Ignore cleanup errors


@pytest.fixture
def docker_container(docker_client_fixture, docker_image) -> Generator[docker.models.containers.Container, None, None]:
    """Create and start a container. Stop and remove after test."""
    client = docker_client_fixture
    container = None
    
    try:
        # Create container with environment variables
        container = client.containers.create(
            image=docker_image,
            environment={
                "MCP_PORT": "3000",
                "MCP_HOST": "0.0.0.0",
            },
            ports={"3000/tcp": None},  # Auto-assign port
            detach=True,
        )
        
        # Start container
        container.start()
        
        # Wait for container to start and check if it's running
        max_wait = 10
        wait_interval = 0.5
        waited = 0
        while waited < max_wait:
            container.reload()
            if container.status == "running":
                break
            elif container.status == "exited":
                # Container exited - get logs to see why
                logs = container.logs().decode("utf-8")
                pytest.fail(f"Container exited immediately. Logs:\n{logs}")
            time.sleep(wait_interval)
            waited += wait_interval
        
        # Final check
        container.reload()
        if container.status != "running":
            logs = container.logs().decode("utf-8")
            pytest.fail(f"Container failed to start. Status: {container.status}. Logs:\n{logs}")
        
        yield container
        
    finally:
        # Cleanup: stop and remove container
        if container:
            try:
                container.reload()
                if container.status == "running":
                    container.stop(timeout=5)
            except Exception:
                pass
            try:
                container.remove(force=True)
            except Exception:
                pass


def test_dockerfile_builds_successfully(docker_image):
    """Test that the Dockerfile builds without errors."""
    # If we get here, the image was built successfully
    assert docker_image is not None


def test_container_starts(docker_container):
    """Test that the container starts and runs."""
    container = docker_container
    
    # Refresh container stats
    container.reload()
    
    # Verify container is running
    assert container.status == "running", f"Container status is {container.status}, expected 'running'"
    
    # Verify container has correct exposed port (check both Config and NetworkSettings)
    exposed_ports = container.attrs.get("Config", {}).get("ExposedPorts", {})
    network_ports = container.attrs.get("NetworkSettings", {}).get("Ports", {})
    assert "3000/tcp" in exposed_ports or "3000/tcp" in network_ports, \
        f"Port 3000/tcp not found in exposed ports. Exposed: {exposed_ports}, Network: {network_ports}"


def test_container_runs_as_non_root(docker_container):
    """Test that the container runs as non-root user (security best practice)."""
    container = docker_container
    
    # Execute a command to check the user
    exec_result = container.exec_run("whoami")
    username = exec_result.output.decode("utf-8").strip()
    
    # Should be appuser, not root
    assert username == "appuser"
    assert username != "root"


def test_uv_not_in_runtime_image(docker_container):
    """Test that uv is not present in the runtime image (only in builder stage)."""
    container = docker_container
    
    # Try to run uv command - should fail (command not found)
    exec_result = container.exec_run("which uv")
    # Command should fail or return empty (uv not found)
    assert exec_result.exit_code != 0 or exec_result.output.decode("utf-8").strip() == ""


def test_python_available_in_container(docker_container):
    """Test that Python is available and working in the container."""
    container = docker_container
    
    # Check Python version
    exec_result = container.exec_run("python --version")
    assert exec_result.exit_code == 0
    output = exec_result.output.decode("utf-8")
    assert "Python 3.11" in output


def test_health_check_endpoint(docker_container):
    """Test that the health check endpoint works."""
    container = docker_container
    
    # Get container port mapping
    container.reload()
    network_ports = container.attrs.get("NetworkSettings", {}).get("Ports", {})
    port_mapping = network_ports.get("3000/tcp")
    if not port_mapping:
        pytest.skip("Container port not mapped")
    
    host_port = port_mapping[0]["HostPort"]
    
    # Wait for the app to fully start (retry with backoff)
    import urllib.request
    import urllib.error
    max_retries = 15
    retry_delay = 1
    last_error = None
    
    for attempt in range(max_retries):
        try:
            response = urllib.request.urlopen(
                f"http://localhost:{host_port}/health",
                timeout=5
            )
            assert response.status == 200
            data = response.read().decode("utf-8")
            assert "healthy" in data.lower() or "status" in data.lower()
            return  # Success
        except (urllib.error.URLError, ConnectionResetError, OSError) as e:
            last_error = e
            if attempt < max_retries - 1:
                time.sleep(retry_delay)
                retry_delay = min(retry_delay * 1.2, 3.0)  # Exponential backoff, max 3 seconds
            else:
                # On last attempt, get container logs for debugging
                logs = container.logs(tail=50).decode("utf-8")
                pytest.fail(f"Health check failed after {max_retries} attempts. Last error: {e}. Container logs:\n{logs}")


def test_mcp_server_listens_on_correct_port(docker_container):
    """Test that the MCP server is listening on the correct port."""
    container = docker_container
    
    # Get container port mapping
    container.reload()
    network_ports = container.attrs.get("NetworkSettings", {}).get("Ports", {})
    port_mapping = network_ports.get("3000/tcp")
    if not port_mapping:
        pytest.skip("Container port not mapped")
    
    host_port = port_mapping[0]["HostPort"]
    
    # Wait for server to start (retry with backoff)
    import socket
    max_retries = 10
    retry_delay = 1
    
    for attempt in range(max_retries):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2)
        result = sock.connect_ex(('localhost', int(host_port)))
        sock.close()
        
        # Result should be 0 if connection successful
        if result == 0:
            return  # Success
        
        if attempt < max_retries - 1:
            time.sleep(retry_delay)
            retry_delay *= 1.2  # Exponential backoff
    
    # If we get here, connection failed - get logs for debugging
    logs = container.logs(tail=50).decode("utf-8")
    pytest.fail(f"Port {host_port} is not listening after {max_retries} attempts. Container logs:\n{logs}")


def test_environment_variables_passed(docker_container):
    """Test that environment variables are correctly passed to the container."""
    container = docker_container
    
    # Check that MCP_PORT is set in container
    exec_result = container.exec_run("printenv MCP_PORT")
    assert exec_result.exit_code == 0
    env_value = exec_result.output.decode("utf-8").strip()
    assert env_value == "3000"
    
    # Check that MCP_HOST is set in container
    exec_result = container.exec_run("printenv MCP_HOST")
    assert exec_result.exit_code == 0
    env_value = exec_result.output.decode("utf-8").strip()
    assert env_value == "0.0.0.0"


def test_container_health_check_configuration(docker_container):
    """Test that the container has health check configured correctly."""
    container = docker_container
    
    # Refresh container to get latest attrs
    container.reload()
    
    # Check health check configuration in image/container
    health_config = container.attrs.get("Config", {}).get("Healthcheck")
    
    # Health check should be configured (either in Dockerfile or container)
    # If not in Config, check if it's defined in the image
    if health_config is None:
        # Try to get from image inspection
        image = container.image
        image_attrs = image.attrs
        health_config = image_attrs.get("Config", {}).get("Healthcheck")
    
    # Verify health check is configured
    assert health_config is not None, "Health check should be configured in Dockerfile"
    
    # Verify health check has a test command
    assert "Test" in health_config or "CMD" in health_config or len(health_config) > 0

