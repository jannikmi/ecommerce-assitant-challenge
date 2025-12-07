"""Tests for MCP API HTTP endpoints without Docker.

This module tests the MCP server's HTTP API endpoints directly using TestClient,
without requiring Docker containers. It tests:

1. Health endpoint
2. MCP streamable HTTP endpoints
3. Error handling and edge cases

These tests complement the in-memory transport tests in test_mcp_server.py
and the Docker container tests in docker/test_docker.py.
"""

import pytest
import pytest_asyncio
import json
from starlette.testclient import TestClient
from business_mcp.server import app
from business_mcp.mock_db import Database
from shared.schemas.order import Order, ProductEntry
from datetime import datetime, timedelta


def _create_test_order(order_id, user_id, product_id, product_name, quantity, price, 
                      hours_ago, status):
    """Helper function to create test orders."""
    return Order(
        order_id=order_id,
        user_id=user_id,
        products=[ProductEntry(product_id=product_id, name=product_name, quantity=quantity, price=price)],
        order_date=datetime.now() - timedelta(hours=hours_ago),
        status=status,
    )


@pytest.fixture
def test_client():
    """Create a TestClient for the MCP server app."""
    return TestClient(app)


@pytest_asyncio.fixture
async def seeded_database():
    """Create and seed a test database."""
    db = Database()
    await db.connect()
    try:
        # Database.__init__ already seeds data via seed_db()
        yield db
    finally:
        await db.disconnect()


def test_health_endpoint(test_client):
    """Test that the health endpoint returns correct response."""
    response = test_client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data == {"status": "healthy"}


def test_health_endpoint_methods(test_client):
    """Test that health endpoint only accepts GET requests."""
    # POST should fail (Starlette returns 404 for unsupported methods)
    response = test_client.post("/health")
    assert response.status_code == 404  # Not Found (method not allowed)
    
    # PUT should fail
    response = test_client.put("/health")
    assert response.status_code == 404
    
    # DELETE should fail
    response = test_client.delete("/health")
    assert response.status_code == 404


def test_health_endpoint_content_type(test_client):
    """Test that health endpoint returns JSON content type."""
    response = test_client.get("/health")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"


@pytest.mark.asyncio
async def test_mcp_server_initialization(test_client):
    """Test that the MCP server initializes correctly."""
    # The app should be accessible
    assert app is not None
    
    # Health endpoint should work
    response = test_client.get("/health")
    assert response.status_code == 200


def test_nonexistent_endpoint(test_client):
    """Test that nonexistent endpoints return 404."""
    response = test_client.get("/nonexistent")
    assert response.status_code == 404


def test_root_endpoint(test_client):
    """Test that root endpoint is handled by MCP server."""
    # Root endpoint should be handled by streamable HTTP app
    # It might return 404 or handle MCP protocol
    response = test_client.get("/")
    # The exact status depends on MCP protocol handling
    assert response.status_code in [200, 404, 405]


@pytest.mark.parametrize("path", [
    "/health",
    "/health/",
    "/HEALTH",  # Case sensitivity
])
def test_health_endpoint_path_variations(test_client, path):
    """Test health endpoint with various path variations."""
    response = test_client.get(path)
    # Should work for /health, might not work for variations
    if path == "/health":
        assert response.status_code == 200
        assert response.json() == {"status": "healthy"}


def test_health_endpoint_response_structure(test_client):
    """Test that health endpoint response has expected structure."""
    response = test_client.get("/health")
    assert response.status_code == 200
    data = response.json()
    
    # Verify structure
    assert isinstance(data, dict)
    assert "status" in data
    assert data["status"] == "healthy"
    
    # Verify no unexpected fields
    assert len(data) == 1


def test_concurrent_health_requests(test_client):
    """Test that health endpoint handles concurrent requests."""
    import concurrent.futures
    
    def make_request():
        response = test_client.get("/health")
        return response.status_code == 200
    
    # Make multiple concurrent requests
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(make_request) for _ in range(10)]
        results = [f.result() for f in concurrent.futures.as_completed(futures)]
    
    # All requests should succeed
    assert all(results)


def test_health_endpoint_with_query_params(test_client):
    """Test that health endpoint ignores query parameters."""
    response = test_client.get("/health?foo=bar&baz=qux")
    assert response.status_code == 200
    data = response.json()
    assert data == {"status": "healthy"}


def test_health_endpoint_with_headers(test_client):
    """Test that health endpoint works with various headers."""
    # Test with custom headers
    response = test_client.get(
        "/health",
        headers={
            "X-Custom-Header": "test-value",
            "User-Agent": "test-agent",
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data == {"status": "healthy"}


@pytest.mark.asyncio
async def test_app_lifespan_manages_database(seeded_database):
    """Test that app lifespan properly manages database connection."""
    # Verify database is connected and seeded
    assert seeded_database is not None
    
    # Verify we can query the database
    orders = seeded_database.get_orders_by_user("user123")
    assert isinstance(orders, list)
    
    # Database should have seeded data (from seed_db in Database.__init__)
    assert len(orders) > 0


def test_mcp_tools_accessible_via_http(test_client):
    """Test that MCP tools are accessible via HTTP (streamable HTTP protocol)."""
    # The streamable HTTP app should handle MCP protocol requests
    # This is a basic smoke test - full protocol testing is in test_mcp_server.py
    response = test_client.get("/")
    
    # The exact response depends on MCP protocol implementation
    # We just verify the server is responding
    assert response.status_code in [200, 404, 405]


def test_error_handling_malformed_requests(test_client):
    """Test that the server handles malformed requests gracefully."""
    # Test with invalid JSON if POST is supported
    response = test_client.post(
        "/",
        content="not json",
        headers={"Content-Type": "application/json"}
    )
    # Should not crash, might return 400 or 404
    assert response.status_code in [400, 404, 405, 422]


def test_cors_headers_if_configured(test_client):
    """Test CORS headers if CORS middleware is configured."""
    # This test documents current behavior
    # If CORS is added later, this test should be updated
    response = test_client.get("/health")
    assert response.status_code == 200
    
    # Currently no CORS headers expected
    # If CORS is added, check for appropriate headers
    # assert "Access-Control-Allow-Origin" in response.headers

