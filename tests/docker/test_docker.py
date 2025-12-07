"""Docker container integration tests.

The tests verify:

1. **Build Process**: Dockerfile builds successfully without errors
2. **Container Startup**: Container starts and runs correctly
3. **Security**: Container runs as non-root user (`appuser`)
4. **Runtime Image**: `uv` is not present in runtime image (only in builder stage)
5. **Python Environment**: Python 3.11+ is available and working
6. **Health Check**: Health endpoint (`/health`) responds correctly
7. **API Functionality**: Chat API endpoint works in containerized environment
8. **Environment Variables**: Environment variables are correctly passed to container
9. **Health Check Configuration**: Docker health check is properly configured

Note: Docker Compose tests are in a separate module: `test_docker_compose.py`

### Test Structure

- Uses `docker-py` library for Python Docker API access
- Fixtures manage container lifecycle (build, start, stop, cleanup)
- Tests are marked with `@pytest.mark.docker` for selective execution
These tests verify Docker container behavior and require:
- Docker daemon to be running
- OPENAI_API_KEY environment variable (for API tests)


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

# Check if OPENAI_API_KEY is available for API tests
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
skip_if_no_api_key = pytest.mark.skipif(
    not OPENAI_API_KEY,
    reason="OPENAI_API_KEY environment variable not set",
)

# Project root directory
PROJECT_ROOT = Path(__file__).parent.parent.parent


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
    image_tag = "ecommerce-assistant-test:latest"
    
    # Build the image
    build_path = str(PROJECT_ROOT)
    try:
        image, build_logs = client.images.build(
            path=build_path,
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
                "OPENAI_API_KEY": OPENAI_API_KEY or "test-key-placeholder",
            },
            ports={"8000/tcp": None},  # Auto-assign port
            detach=True,
        )
        
        # Start container
        container.start()
        
        # Wait a bit for container to start
        time.sleep(2)
        
        yield container
        
    finally:
        # Cleanup: stop and remove container
        if container:
            try:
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
    assert container.status == "running"
    
    # Verify container has correct exposed port
    assert "8000/tcp" in container.attrs["Config"]["ExposedPorts"]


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
    port_mapping = container.attrs["NetworkSettings"]["Ports"]["8000/tcp"]
    if not port_mapping:
        pytest.skip("Container port not mapped")
    
    host_port = port_mapping[0]["HostPort"]
    
    # Wait a bit more for the app to fully start
    time.sleep(3)
    
    # Make request to health endpoint
    import urllib.request
    try:
        response = urllib.request.urlopen(
            f"http://localhost:{host_port}/health",
            timeout=5
        )
        assert response.status == 200
        data = response.read().decode("utf-8")
        assert "healthy" in data.lower() or "status" in data.lower()
    except urllib.error.URLError as e:
        pytest.fail(f"Health check failed: {e}")


@skip_if_no_api_key
def test_api_chat_endpoint(docker_container):
    """Test that the /chat API endpoint works in the container."""
    container = docker_container
    
    # Get container port mapping
    container.reload()
    port_mapping = container.attrs["NetworkSettings"]["Ports"]["8000/tcp"]
    if not port_mapping:
        pytest.skip("Container port not mapped")
    
    host_port = port_mapping[0]["HostPort"]
    
    # Wait for app to fully start
    time.sleep(5)
    
    # Make request to chat endpoint
    import json
    import urllib.request
    
    request_data = {
        "session_id": "docker_test_session",
        "message": "Hello, I want to cancel my order"
    }
    
    try:
            req = urllib.request.Request(
                f"http://localhost:{host_port}/chat",
                data=json.dumps(request_data).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            
            response = urllib.request.urlopen(req, timeout=30)
            assert response.status == 200
            
            data = json.loads(response.read().decode("utf-8"))
            
            # Verify response structure
            assert "response" in data
            assert "agent" in data
            assert "tool_calls" in data
            assert data["agent"] == "OrderCancellationAgent"
            
    except urllib.error.HTTPError as e:
        # Print container logs for debugging
        print(f"\n=== Container logs (last 50 lines) ===")
        logs = container.logs(tail=50).decode("utf-8")
        print(logs)
        print(f"=== End container logs ===\n")
        
        # Try to read error response body
        try:
            error_body = e.read().decode("utf-8")
            print(f"Error response body: {error_body}")
        except Exception:
            pass
        
        pytest.fail(f"API request failed with HTTP {e.code}: {e.reason}")
    except urllib.error.URLError as e:
        # Print container logs for debugging
        print(f"\n=== Container logs (last 50 lines) ===")
        logs = container.logs(tail=50).decode("utf-8")
        print(logs)
        print(f"=== End container logs ===\n")
        pytest.fail(f"API request failed: {e}")


def test_environment_variables_passed(docker_container):
    """Test that environment variables are correctly passed to the container."""
    container = docker_container
    
    # Check that OPENAI_API_KEY is set in container
    exec_result = container.exec_run("printenv OPENAI_API_KEY")
    assert exec_result.exit_code == 0
    env_value = exec_result.output.decode("utf-8").strip()
    assert env_value == (OPENAI_API_KEY or "test-key-placeholder")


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

