"""Docker Compose integration tests.

These tests verify that docker-compose.yml works correctly and can be used to build,
start, and manage the application services.

The tests verify:

1. **File Existence**: docker-compose.yml file exists in the project root
2. **Configuration Validity**: docker-compose.yml has valid syntax and configuration
3. **Build Process**: docker-compose can successfully build the service
4. **Service Startup**: docker-compose can start services and they run correctly
5. **Health Checks**: Health checks work when services are started via docker-compose
6. **Environment Variables**: Environment variables are correctly passed to containers via docker-compose

### Test Structure

- Uses `subprocess` to run `docker compose` commands
- Fixtures manage docker-compose project lifecycle (start, stop, cleanup)
- Tests use isolated project names to avoid conflicts
- Automatic cleanup of containers and volumes after tests

### Best Practices Followed

- **Isolation**: Each test uses a unique project name to avoid conflicts
- **Cleanup**: Containers and volumes are automatically cleaned up after tests
- **Error Handling**: Tests fail fast with clear error messages
- **Timeouts**: All subprocess calls have timeouts to prevent hanging
- **Environment Variables**: Tests verify environment variable passing works correctly

### Prerequisites

- Docker daemon must be running
- `docker compose` command must be available (Docker Compose V2)
- `OPENAI_API_KEY` environment variable (for API tests)
"""

import os
import time
import subprocess
import pytest
import urllib.request
from pathlib import Path

# Project root directory
PROJECT_ROOT = Path(__file__).parent.parent.parent

# Check if OPENAI_API_KEY is available for API tests
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
skip_if_no_api_key = pytest.mark.skipif(
    not OPENAI_API_KEY,
    reason="OPENAI_API_KEY environment variable not set",
)


@pytest.fixture
def docker_compose_project():
    """Fixture to manage docker-compose project lifecycle.
    
    Creates an isolated docker-compose project with a unique name to avoid
    conflicts with other running containers. Automatically cleans up after tests.
    """
    compose_file = PROJECT_ROOT / "docker-compose.yml"
    project_name = "ecommerce-assistant-test"
    
    # Ensure docker-compose is available
    try:
        subprocess.run(
            ["docker", "compose", "version"],
            check=True,
            capture_output=True,
            timeout=5
        )
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        pytest.skip("docker compose command not available")
    
    yield {
        "compose_file": compose_file,
        "project_name": project_name,
    }
    
    # Cleanup: stop and remove containers
    try:
        subprocess.run(
            ["docker", "compose", "-f", str(compose_file), "-p", project_name, "down", "-v"],
            check=False,
            capture_output=True,
            timeout=30
        )
    except Exception:
        pass  # Ignore cleanup errors


def test_docker_compose_file_exists():
    """Test that docker-compose.yml file exists in the project root."""
    compose_file = PROJECT_ROOT / "docker-compose.yml"
    assert compose_file.exists(), "docker-compose.yml file should exist"


def test_docker_compose_config_valid(docker_compose_project):
    """Test that docker-compose.yml has valid configuration syntax.
    
    Uses `docker compose config` to validate the compose file without
    actually starting any services.
    """
    compose_file = docker_compose_project["compose_file"]
    project_name = docker_compose_project["project_name"]
    
    # Validate compose file syntax
    result = subprocess.run(
        ["docker", "compose", "-f", str(compose_file), "-p", project_name, "config"],
        capture_output=True,
        text=True,
        timeout=10
    )
    
    assert result.returncode == 0, f"docker-compose config failed: {result.stderr}"


def test_docker_compose_builds_successfully(docker_compose_project):
    """Test that docker-compose can build the service.
    
    Verifies that `docker compose build` completes successfully,
    ensuring the Dockerfile and build context are correct.
    """
    compose_file = docker_compose_project["compose_file"]
    project_name = docker_compose_project["project_name"]
    
    # Build the service
    result = subprocess.run(
        ["docker", "compose", "-f", str(compose_file), "-p", project_name, "build"],
        capture_output=True,
        text=True,
        timeout=300  # 5 minutes for build
    )
    
    assert result.returncode == 0, f"docker-compose build failed: {result.stderr}"


def _wait_for_health_endpoint(
    url: str, 
    max_attempts: int = 30, 
    initial_delay: float = 1.0,
    debug_info: str | None = None
) -> None:
    """Wait for a health endpoint to become available with exponential backoff.
    
    Args:
        url: The health endpoint URL to check
        max_attempts: Maximum number of attempts
        initial_delay: Initial delay between attempts in seconds
        debug_info: Optional debug information to include in error message
    """
    delay = initial_delay
    last_error = None
    
    for attempt in range(max_attempts):
        try:
            response = urllib.request.urlopen(url, timeout=5)
            if response.status == 200:
                data = response.read().decode("utf-8")
                if "healthy" in data.lower() or "status" in data.lower():
                    return
                last_error = f"Health endpoint returned unexpected data: {data}"
            else:
                last_error = f"Health endpoint returned status {response.status}"
        except (urllib.error.URLError, ConnectionResetError, OSError, ConnectionError) as e:
            # Connection errors are expected while service is starting
            last_error = f"{type(e).__name__}: {e}"
        
        if attempt < max_attempts - 1:
            time.sleep(delay)
            delay = min(delay * 1.2, 3.0)  # Exponential backoff, max 3 seconds
    
    error_msg = f"Health endpoint {url} not available after {max_attempts} attempts. Last error: {last_error}"
    if debug_info:
        error_msg += f"\n{debug_info}"
    pytest.fail(error_msg)


def _get_container_logs(compose_file: Path, project_name: str, service: str) -> str:
    """Get logs from a docker compose service.
    
    Args:
        compose_file: Path to docker-compose.yml
        project_name: Docker compose project name
        service: Service name to get logs from
    
    Returns:
        Log output as string
    """
    try:
        result = subprocess.run(
            ["docker", "compose", "-f", str(compose_file), "-p", project_name, "logs", "--tail", "50", service],
            capture_output=True,
            text=True,
            timeout=10
        )
        return result.stdout if result.returncode == 0 else f"Failed to get logs: {result.stderr}"
    except Exception as e:
        return f"Error getting logs: {e}"


@skip_if_no_api_key
def test_docker_compose_starts_and_health_check(docker_compose_project):
    """Test that docker-compose can start the service and health check works.
    
    Verifies:
    - Services can be started with `docker compose up`
    - Containers are running
    - Health endpoint is accessible and responds correctly
    """
    compose_file = docker_compose_project["compose_file"]
    project_name = docker_compose_project["project_name"]
    
    # Set environment variables for the test
    # Use test-specific port to avoid conflicts with running services
    test_mcp_port = "3001"
    env = os.environ.copy()
    env["OPENAI_API_KEY"] = OPENAI_API_KEY
    env["MCP_PORT"] = test_mcp_port
    
    # Start the service
    result = subprocess.run(
        ["docker", "compose", "-f", str(compose_file), "-p", project_name, "up", "-d"],
        capture_output=True,
        text=True,
        timeout=60,
        env=env
    )
    
    assert result.returncode == 0, f"docker-compose up failed: {result.stderr}"
    
    try:
        # Wait a bit for containers to start, then check status
        time.sleep(3)
        
        # Check container status early to catch restart loops
        for attempt in range(10):
            result = subprocess.run(
                ["docker", "compose", "-f", str(compose_file), "-p", project_name, "ps", "--format", "json"],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                ps_output = result.stdout.lower()
                # Check if containers are restarting (indicates crash loop)
                if "restarting" in ps_output or '"state":"restarting"' in ps_output:
                    if attempt >= 5:  # Give it a few attempts before failing
                        api_logs = _get_container_logs(compose_file, project_name, "ecommerce-assistant-api")
                        mcp_logs = _get_container_logs(compose_file, project_name, "ecommerce-business-mcp")
                        pytest.fail(
                            f"Containers are restarting (likely crash loop). PS output: {result.stdout}\n"
                            f"API logs:\n{api_logs}\n"
                            f"MCP logs:\n{mcp_logs}"
                        )
                    time.sleep(2)
                    continue
                
                # Check if containers are running
                if "running" in ps_output or '"state":"running"' in ps_output:
                    break
                    
            time.sleep(2)
        else:
            # Final check after loop
            result = subprocess.run(
                ["docker", "compose", "-f", str(compose_file), "-p", project_name, "ps", "--format", "json"],
                capture_output=True,
                text=True,
                timeout=10
            )
        
        assert result.returncode == 0, "Failed to check container status"
        
        # Verify containers are running (not restarting)
        ps_output = result.stdout.lower()
        if "restarting" in ps_output or '"state":"restarting"' in ps_output:
            api_logs = _get_container_logs(compose_file, project_name, "ecommerce-assistant-api")
            mcp_logs = _get_container_logs(compose_file, project_name, "ecommerce-business-mcp")
            pytest.fail(
                f"Containers are restarting. PS output: {result.stdout}\n"
                f"API logs:\n{api_logs}\n"
                f"MCP logs:\n{mcp_logs}"
            )
        
        if "running" not in ps_output and '"state":"running"' not in ps_output:
            # Get logs for debugging
            api_logs = _get_container_logs(compose_file, project_name, "ecommerce-assistant-api")
            mcp_logs = _get_container_logs(compose_file, project_name, "ecommerce-business-mcp")
            pytest.fail(
                f"Containers not running. PS output: {result.stdout}\n"
                f"API logs:\n{api_logs}\n"
                f"MCP logs:\n{mcp_logs}"
            )
        
        # Wait for MCP server to be healthy first (API depends on it)
        # Use the test-specific port we set in the environment
        try:
            _wait_for_health_endpoint(f"http://localhost:{test_mcp_port}/health", max_attempts=20, initial_delay=1.0)
        except Exception as mcp_error:
            api_logs = _get_container_logs(compose_file, project_name, "ecommerce-assistant-api")
            mcp_logs = _get_container_logs(compose_file, project_name, "ecommerce-business-mcp")
            pytest.fail(
                f"MCP server health check failed: {mcp_error}\n"
                f"MCP logs:\n{mcp_logs}\n"
                f"API logs:\n{api_logs}"
            )
        
        # Wait for services to be healthy (with shorter timeout)
        wait_result = subprocess.run(
            ["docker", "compose", "-f", str(compose_file), "-p", project_name, "wait", "--timeout", "60"],
            capture_output=True,
            text=True,
            timeout=65
        )
        
        # Test API health endpoint with retry logic
        # Get logs and status before attempting health check for better debugging
        api_logs = _get_container_logs(compose_file, project_name, "ecommerce-assistant-api")
        mcp_logs = _get_container_logs(compose_file, project_name, "ecommerce-business-mcp")
        
        # Check container status
        status_result = subprocess.run(
            ["docker", "compose", "-f", str(compose_file), "-p", project_name, "ps", "--format", "json"],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        debug_info = (
            f"Container status: {status_result.stdout}\n"
            f"API logs:\n{api_logs}\n"
            f"MCP logs:\n{mcp_logs}"
        )
        
        _wait_for_health_endpoint(
            "http://localhost:8000/health", 
            max_attempts=30, 
            initial_delay=1.0,
            debug_info=debug_info
        )
    
    except Exception as e:
        # Get logs for debugging on failure
        api_logs = _get_container_logs(compose_file, project_name, "ecommerce-assistant-api")
        mcp_logs = _get_container_logs(compose_file, project_name, "ecommerce-business-mcp")
        pytest.fail(
            f"Test failed with error: {e}\n"
            f"API logs:\n{api_logs}\n"
            f"MCP logs:\n{mcp_logs}"
        )
    
    finally:
        # Stop the service
        subprocess.run(
            ["docker", "compose", "-f", str(compose_file), "-p", project_name, "stop"],
            capture_output=True,
            timeout=30
        )


def test_docker_compose_environment_variables(docker_compose_project):
    """Test that docker-compose passes environment variables correctly.
    
    Verifies that environment variables set in the shell are correctly
    passed to containers when using docker-compose.
    """
    compose_file = docker_compose_project["compose_file"]
    project_name = docker_compose_project["project_name"]
    
    # Set test environment variables
    # Use test-specific port to avoid conflicts with running services
    test_mcp_port = "3002"
    test_key = "test-api-key-12345"
    env = os.environ.copy()
    env["OPENAI_API_KEY"] = test_key
    env["MCP_PORT"] = test_mcp_port
    
    # Start the service
    result = subprocess.run(
        ["docker", "compose", "-f", str(compose_file), "-p", project_name, "up", "-d"],
        capture_output=True,
        text=True,
        timeout=60,
        env=env
    )
    
    assert result.returncode == 0, f"docker-compose up failed: {result.stderr}"
    
    try:
        # Wait for container to start
        time.sleep(3)
        
        # Get API container ID (the one that should have OPENAI_API_KEY)
        result = subprocess.run(
            ["docker", "compose", "-f", str(compose_file), "-p", project_name, "ps", "-q", "ecommerce-assistant-api"],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        if result.returncode == 0 and result.stdout.strip():
            container_id = result.stdout.strip()
            
            # Check environment variable in container
            result = subprocess.run(
                ["docker", "exec", container_id, "printenv", "OPENAI_API_KEY"],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            assert result.returncode == 0, f"Failed to check environment variable: {result.stderr}"
            assert result.stdout.strip() == test_key, f"Expected {test_key}, got {result.stdout.strip()}"
        else:
            pytest.fail(f"API container not found. PS output: {result.stdout}")
    
    finally:
        # Stop the service
        subprocess.run(
            ["docker", "compose", "-f", str(compose_file), "-p", project_name, "stop"],
            capture_output=True,
            timeout=30
        )

