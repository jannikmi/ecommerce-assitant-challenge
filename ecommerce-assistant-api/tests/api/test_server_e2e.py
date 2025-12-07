"""End-to-end integration tests for the FastAPI HTTP server.

These tests use real agents and LLM calls, requiring OPENAI_API_KEY to be set.
"""

import pytest
from environs import Env
from httpx import AsyncClient, ASGITransport

from assistant_api.server import app
from assistant_api.inference.openai_client import OpenAIClient
from assistant_api.settings.llm import LLMSettings
from assistant_api.agents.order_cancellation_agent import create_order_cancellation_agent

# Check if OPENAI_API_KEY is available
env = Env()
OPENAI_API_KEY = env.str("OPENAI_API_KEY", default=None)
skip_if_no_api_key = pytest.mark.skipif(
    not OPENAI_API_KEY,
    reason="OPENAI_API_KEY environment variable not set",
)


@pytest.fixture
async def real_agent():
    """Create a real OrderCancellationAgent instance with MCP server connection."""
    llm_settings = LLMSettings()
    llm = OpenAIClient(llm_settings)
    agent = create_order_cancellation_agent(llm)
    
    # Start the tool registry to connect to MCP server
    await agent.tool_registry.start()
    
    yield agent
    
    # Cleanup
    try:
        await agent.tool_registry.stop()
    except Exception:
        # Ignore cleanup errors
        pass


@pytest.fixture
async def client_with_real_agent(real_agent):
    """Create an async test client with a real agent in app state."""
    # Set the real agent in app state
    app.state.agent = real_agent
    
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test"
    ) as client:
        yield client


@skip_if_no_api_key
@pytest.mark.asyncio
async def test_chat_endpoint_e2e_simple_request(client_with_real_agent):
    """E2E test: Simple chat request that asks for order ID.
    
    This test verifies the full stack:
    - FastAPI endpoint receives request
    - Agent processes the request with real LLM
    - Agent responds asking for order ID
    - Response is properly formatted
    """
    request_data = {
        "session_id": "e2e_test_session_001",
        "message": "I want to cancel my order"
    }
    
    response = await client_with_real_agent.post("/chat", json=request_data)
    
    # Verify response structure
    assert response.status_code == 200
    data = response.json()
    
    # Check required fields
    assert "response" in data
    assert "agent" in data
    assert "tool_calls" in data
    assert "handover" in data
    
    # Verify agent name
    assert data["agent"] == "OrderCancellationAgent"
    
    # Verify response contains a message (agent should ask for order ID)
    assert isinstance(data["response"], str)
    assert len(data["response"]) > 0
    
    # Verify tool_calls is a list
    assert isinstance(data["tool_calls"], list)
    
    # The agent should ask for order ID, so response should mention order ID or similar
    response_text = data["response"].lower()
    # The agent might ask for order ID or order information
    assert any(keyword in response_text for keyword in ["order", "id", "number", "cancel"])

