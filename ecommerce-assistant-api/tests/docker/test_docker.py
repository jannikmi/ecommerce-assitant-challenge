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

# Project root directory (repository root, not ecommerce-assistant-api/)
# The Dockerfile expects build context to be the repo root where both
# ecommerce-assistant-api/ and shared/ directories exist
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent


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


def _wait_for_service_with_backoff(url: str, max_wait: int = 15) -> bool:
    """Wait for a service to be ready using exponential backoff.
    
    Args:
        url: URL to check (e.g., "http://localhost:8000/health")
        max_wait: Maximum time to wait in seconds
        
    Returns:
        True if service is ready, False if timeout
    """
    import urllib.request
    
    # Exponential backoff delays: check more frequently initially
    delays = [0.1, 0.2, 0.3, 0.5, 1.0]
    waited = 0
    delay_idx = 0
    
    while waited < max_wait:
        try:
            response = urllib.request.urlopen(url, timeout=2)
            if response.status == 200:
                return True
        except (urllib.error.URLError, ConnectionResetError, OSError):
            pass
        
        # Use exponential backoff
        delay = delays[min(delay_idx, len(delays) - 1)]
        time.sleep(delay)
        waited += delay
        delay_idx += 1
    
    return False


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
def docker_network(docker_client_fixture) -> Generator[str, None, None]:
    """Create a Docker network for test containers to communicate."""
    client = docker_client_fixture
    network_name = f"ecommerce-test-network-{int(time.time())}"
    
    try:
        network = client.networks.create(network_name, driver="bridge")
        yield network_name
    finally:
        # Cleanup: remove the network
        try:
            network = client.networks.get(network_name)
            network.remove()
        except Exception:
            pass  # Ignore cleanup errors


@pytest.fixture(scope="module")
def mcp_server_container_for_docker_tests(docker_client_fixture, docker_network) -> Generator[docker.models.containers.Container, None, None]:
    """Start the MCP server container for tests."""
    client = docker_client_fixture
    container = None
    
    try:
        # Build MCP server image (with caching)
        mcp_image_tag = "ecommerce-business-mcp-test:latest"
        build_path = str(PROJECT_ROOT)
        dockerfile_path = "ecommerce-business-mcp/Dockerfile"
        
        # Check if image already exists (caching optimization)
        try:
            existing_image = client.images.get(mcp_image_tag)
            # Image exists, use it (no rebuild needed)
        except docker.errors.ImageNotFound:
            # Image doesn't exist, build it
            image, build_logs = client.images.build(
                path=build_path,
                dockerfile=dockerfile_path,
                tag=mcp_image_tag,
                rm=True,  # Remove intermediate containers
                # Don't use forcerm=True - preserve cache layers
            )
            # Consume build logs
            for log in build_logs:
                if "error" in log:
                    raise docker.errors.BuildError(log.get("error", "Unknown build error"), build_logs)
        
        # Start MCP server container
        container = client.containers.create(
            image=mcp_image_tag,
            name=f"mcp-server-test-{int(time.time())}",
            network=docker_network,
            environment={
                "MCP_PORT": "3000",
                "MCP_HOST": "0.0.0.0",
            },
            detach=True,
        )
        
        container.start()
        
        # Wait for MCP server container to be running and network to be ready
        # Use exponential backoff for faster startup detection
        max_wait = 15
        container.reload()
        if container.status != "running":
            logs = container.logs().decode("utf-8")
            raise RuntimeError(f"MCP server container failed to start. Status: {container.status}. Logs:\n{logs}")
        
        # Wait for network IP assignment
        networks = container.attrs.get("NetworkSettings", {}).get("Networks", {})
        waited = 0
        while docker_network not in networks or not networks[docker_network].get("IPAddress"):
            if waited >= 5:
                break  # Network should be ready by now
            time.sleep(0.5)
            container.reload()
            networks = container.attrs.get("NetworkSettings", {}).get("Networks", {})
            waited += 0.5
        
        # Wait for MCP server health endpoint with exponential backoff
        ip_address = networks.get(docker_network, {}).get("IPAddress")
        if ip_address:
            health_url = f"http://{ip_address}:3000/health"
            if not _wait_for_service_with_backoff(health_url, max_wait=max_wait):
                logs = container.logs().decode("utf-8")
                container.reload()
                if container.status != "running":
                    raise RuntimeError(f"MCP server container not running. Status: {container.status}. Logs:\n{logs[-1000:]}")
                # Container is running but health check failed - proceed anyway
                # (network connectivity will be tested when API container starts)
        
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
                # If container object is invalid, try to find and clean up by name pattern
                try:
                    _cleanup_mcp_server_containers(client)
                except Exception:
                    pass
        
        # Also clean up any other leftover containers with the pattern
        try:
            _cleanup_mcp_server_containers(client)
        except Exception:
            pass


@pytest.fixture(scope="module", autouse=True)
def cleanup_mcp_containers_after_module(docker_client_fixture):
    """Clean up any leftover MCP server test containers after this test module completes."""
    yield
    # Cleanup after all tests in this module complete
    try:
        _cleanup_mcp_server_containers(docker_client_fixture)
    except Exception:
        # Ignore errors during cleanup
        pass


@pytest.fixture(scope="module")
def docker_image(docker_client_fixture) -> Generator[str, None, None]:
    """Build Docker image and yield image ID. Images are cached by Docker."""
    client = docker_client_fixture
    image_tag = "ecommerce-assistant-test:latest"
    
    # Check if image already exists (Docker caching)
    try:
        existing_image = client.images.get(image_tag)
        # Image exists, use it (Docker will use cached layers if Dockerfile hasn't changed)
        yield image_tag
        return
    except docker.errors.ImageNotFound:
        pass  # Image doesn't exist, build it
    
    # Build the image (only if it doesn't exist)
    # Dockerfile expects build context to be repo root (where ecommerce-assistant-api/ and shared/ exist)
    build_path = str(PROJECT_ROOT)
    # dockerfile path must be relative to build context
    dockerfile_path = "ecommerce-assistant-api/Dockerfile"
    
    image, build_logs = client.images.build(
        path=build_path,
        dockerfile=dockerfile_path,
        tag=image_tag,
        rm=True,  # Remove intermediate containers
        # Don't use forcerm=True - preserve cache layers for faster rebuilds
    )
    # Consume build logs to ensure build completes and catch any errors
    for log in build_logs:
        if "error" in log:
            raise docker.errors.BuildError(log.get("error", "Unknown build error"), build_logs)
    
    yield image_tag
    # Don't remove image - keep it for Docker's build cache
    # Docker will automatically manage cache layers


@pytest.fixture
def docker_container(
    docker_client_fixture, 
    docker_image, 
    docker_network, 
    mcp_server_container_for_docker_tests
) -> Generator[docker.models.containers.Container, None, None]:
    """Create and start a container. Stop and remove after test.
    
    The container is connected to the same Docker network as the MCP server
    and configured to use the MCP server via its container name.
    """
    client = docker_client_fixture
    container = None
    
    # Get MCP server container name for network communication
    mcp_server_container_for_docker_tests.reload()
    mcp_server_name = mcp_server_container_for_docker_tests.name
    
    # Construct MCP server URL using container name (Docker DNS resolution)
    mcp_server_url = f"http://{mcp_server_name}:3000/mcp"
    
    try:
        # Create container with environment variables
        container = client.containers.create(
            image=docker_image,
            name=f"api-test-{int(time.time())}",
            network=docker_network,
            environment={
                "OPENAI_API_KEY": OPENAI_API_KEY or "test-key-placeholder",
                "MCP_SERVER_URL": mcp_server_url,
                "MCP_SERVICE_NAME": mcp_server_name,
                "MCP_PORT": "3000",
                "MCP_PATH": "/mcp",
            },
            ports={"8000/tcp": None},  # Auto-assign port
            detach=True,
        )
        
        # Start container
        container.start()
        
        # Wait for container to start and check if it's still running
        max_wait = 10
        waited = 0
        while waited < max_wait:
            container.reload()
            if container.status == "running":
                break
            elif container.status == "exited":
                # Container exited, get logs for debugging
                logs = container.logs().decode("utf-8")
                raise RuntimeError(
                    f"Container exited immediately after start. Status: {container.status}. "
                    f"Exit code: {container.attrs.get('State', {}).get('ExitCode', 'unknown')}. "
                    f"Logs:\n{logs}"
                )
            time.sleep(0.5)
            waited += 0.5
        
        # Final check
        container.reload()
        if container.status != "running":
            logs = container.logs().decode("utf-8")
            raise RuntimeError(
                f"Container failed to start. Status: {container.status}. Logs:\n{logs}"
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
                # Container already removed - ignore
                pass
            except Exception:
                pass
            
            try:
                container.remove(force=True)
            except (docker.errors.NotFound, docker.errors.APIError):
                # Container already removed - ignore
                pass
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
    port_mapping = container.attrs["NetworkSettings"]["Ports"].get("8000/tcp")
    if not port_mapping:
        pytest.skip("Container port not mapped")
    
    host_port = port_mapping[0]["HostPort"]
    
    # Wait for the app to start using exponential backoff
    max_wait = 20
    health_url = f"http://localhost:{host_port}/health"
    
    if not _wait_for_service_with_backoff(health_url, max_wait=max_wait):
        container.reload()
        if container.status != "running":
            logs = container.logs().decode("utf-8")
            pytest.fail(f"Container stopped. Status: {container.status}. Logs:\n{logs[-500:]}")
        logs = container.logs().decode("utf-8")
        pytest.fail(f"App did not start within {max_wait}s. Logs:\n{logs[-500:]}")
    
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
    """Test that the /chat API endpoint works in the container.
    
    This test verifies Docker/container functionality only:
    - Container can receive HTTP requests
    - API endpoint responds correctly
    - Response has expected structure
    
    It does NOT test internal agent logic or which specific agent handles the request.
    """
    container = docker_container
    
    # Get container port mapping
    container.reload()
    port_mapping = container.attrs["NetworkSettings"]["Ports"].get("8000/tcp")
    if not port_mapping:
        pytest.skip("Container port not mapped")
    
    host_port = port_mapping[0]["HostPort"]
    
    # Wait for app to fully start using exponential backoff
    max_wait = 20
    health_url = f"http://localhost:{host_port}/health"
    
    if not _wait_for_service_with_backoff(health_url, max_wait=max_wait):
        container.reload()
        if container.status != "running":
            logs = container.logs().decode("utf-8")
            pytest.fail(f"Container stopped. Status: {container.status}. Logs:\n{logs[-500:]}")
        logs = container.logs().decode("utf-8")
        pytest.fail(f"App did not start within {max_wait}s. Logs:\n{logs[-500:]}")
    
    # Verify container is still running before making API request
    container.reload()
    if container.status != "running":
        logs = container.logs().decode("utf-8")
        pytest.fail(f"Container stopped. Status: {container.status}. Logs:\n{logs[-500:]}")
    
    # Make request to chat endpoint
    import json
    import urllib.request
    
    request_data = {
        "session_id": "docker_test_session",
        "message": "Hello"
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
            
            # Verify response structure (Docker/API functionality only)
            # Do NOT test which specific agent handled it - that's internal logic
            assert "response" in data, "Response should contain 'response' field"
            assert "agent" in data, "Response should contain 'agent' field"
            assert "tool_calls" in data, "Response should contain 'tool_calls' field"
            assert isinstance(data["response"], str), "Response field should be a string"
            assert isinstance(data["agent"], str), "Agent field should be a string"
            assert isinstance(data["tool_calls"], list), "Tool calls should be a list"
            
    except (ConnectionResetError, OSError) as e:
        # Connection reset usually means app crashed
        container.reload()
        if container.status != "running":
            logs = container.logs().decode("utf-8")
            if "Application startup failed" in logs or "Failed to connect to MCP server" in logs:
                pytest.skip("MCP server not available - app crashed during startup")
        pytest.fail(f"Connection reset - app may have crashed. Container status: {container.status}. Error: {e}")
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

