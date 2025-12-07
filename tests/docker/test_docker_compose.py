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
    
    # Set environment variable for the test
    env = os.environ.copy()
    env["OPENAI_API_KEY"] = OPENAI_API_KEY
    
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
        # Wait for service to be ready
        time.sleep(5)
        
        # Check that container is running
        result = subprocess.run(
            ["docker", "compose", "-f", str(compose_file), "-p", project_name, "ps", "--format", "json"],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        assert result.returncode == 0, "Failed to check container status"
        assert "running" in result.stdout.lower() or '"State":"running"' in result.stdout
        
        # Test health endpoint
        try:
            response = urllib.request.urlopen("http://localhost:8000/health", timeout=5)
            assert response.status == 200
            data = response.read().decode("utf-8")
            assert "healthy" in data.lower() or "status" in data.lower()
        except urllib.error.URLError as e:
            pytest.fail(f"Health check failed: {e}")
    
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
    
    # Set test environment variable
    test_key = "test-api-key-12345"
    env = os.environ.copy()
    env["OPENAI_API_KEY"] = test_key
    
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
        
        # Get container name
        result = subprocess.run(
            ["docker", "compose", "-f", str(compose_file), "-p", project_name, "ps", "-q"],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        if result.returncode == 0 and result.stdout.strip():
            container_id = result.stdout.strip().split("\n")[0]
            
            # Check environment variable in container
            result = subprocess.run(
                ["docker", "exec", container_id, "printenv", "OPENAI_API_KEY"],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            assert result.returncode == 0
            assert result.stdout.strip() == test_key
    
    finally:
        # Stop the service
        subprocess.run(
            ["docker", "compose", "-f", str(compose_file), "-p", project_name, "stop"],
            capture_output=True,
            timeout=30
        )

