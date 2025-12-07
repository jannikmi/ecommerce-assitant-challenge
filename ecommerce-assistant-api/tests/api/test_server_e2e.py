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
from assistant_api.agents.order_identification_agent import create_order_identification_agent
from assistant_api.agents.orchestrator_agent import create_orchestrator_agent
from assistant_api.rag.service import RAGService
from pathlib import Path
from assistant_api.agent_base.tools import ToolRegistry

# Check if OPENAI_API_KEY is available
env = Env()
OPENAI_API_KEY = env.str("OPENAI_API_KEY", default=None)
skip_if_no_api_key = pytest.mark.skipif(
    not OPENAI_API_KEY,
    reason="OPENAI_API_KEY environment variable not set",
)


@pytest.fixture
async def orchestrator_agent_setup():
    """Create orchestrator agent and all dependencies for E2E testing."""
    llm_settings = LLMSettings()
    llm = OpenAIClient(llm_settings)
    
    # Create identification and cancellation agents (used by orchestrator tools)
    identification_agent = create_order_identification_agent(llm)
    cancellation_agent = create_order_cancellation_agent(llm)
    
    await identification_agent.tool_registry.start()
    await cancellation_agent.tool_registry.start()
    
    # Create RAGService
    rag_tool_registry = ToolRegistry()
    import os
    mcp_server_url = os.getenv("MCP_SERVER_URL")
    if not mcp_server_url:
        mcp_service_name = os.getenv("MCP_SERVICE_NAME", "ecommerce-business-mcp")
        mcp_port = os.getenv("MCP_PORT", "3000")
        mcp_path = os.getenv("MCP_PATH", "/mcp")
        mcp_server_url = f"http://{mcp_service_name}:{mcp_port}{mcp_path}"
    
    rag_tool_registry.register_mcp_server(mcp_server_url)
    await rag_tool_registry.start()
    
    product_info_prompt_path = Path(__file__).parent.parent.parent / "src" / "assistant_api" / "prompts" / "product_information.txt"
    rag_service = RAGService(
        llm=llm,
        tool_registry=rag_tool_registry,
        prompt_template_path=product_info_prompt_path
    )
    
    # Create orchestrator agent
    orchestrator_agent = create_orchestrator_agent(
        llm=llm,
        identification_agent=identification_agent,
        cancellation_agent=cancellation_agent,
        rag_service=rag_service
    )
    
    await orchestrator_agent.tool_registry.start()
    
    yield {
        "orchestrator_agent": orchestrator_agent,
        "identification_agent": identification_agent,
        "cancellation_agent": cancellation_agent,
        "rag_service": rag_service,
    }
    
    # Cleanup
    try:
        await orchestrator_agent.tool_registry.stop()
        await identification_agent.tool_registry.stop()
        await cancellation_agent.tool_registry.stop()
        await rag_tool_registry.stop()
    except Exception:
        # Ignore cleanup errors
        pass


@pytest.fixture
async def client_with_real_agent(orchestrator_agent_setup):
    """Create an async test client with orchestrator agent in app state."""
    # Set the orchestrator agent and dependencies in app state (matching server setup)
    app.state.orchestrator_agent = orchestrator_agent_setup["orchestrator_agent"]
    app.state.identification_agent = orchestrator_agent_setup["identification_agent"]
    app.state.cancellation_agent = orchestrator_agent_setup["cancellation_agent"]
    app.state.rag_service = orchestrator_agent_setup["rag_service"]
    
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
    
    # Verify agent name (should be OrchestratorAgent now)
    assert data["agent"] == "OrchestratorAgent"
    
    # Verify response contains a message (agent should ask for order ID)
    assert isinstance(data["response"], str)
    assert len(data["response"]) > 0
    
    # Verify tool_calls is a list
    assert isinstance(data["tool_calls"], list)
    
    # The agent should ask for order ID, so response should mention order ID or similar
    response_text = data["response"].lower()
    # The agent might ask for order ID or order information
    assert any(keyword in response_text for keyword in ["order", "id", "number", "cancel"])

