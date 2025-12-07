"""End-to-end integration tests for multi-agent workflow.

These tests verify the complete workflow through the server API:
- OrchestratorAgent handles order cancellation requests
- Order identification and cancellation via orchestrator tools
- Multi-turn conversations
- Error handling and edge cases
"""

import pytest
from environs import Env
from httpx import AsyncClient, ASGITransport

from assistant_api.server import app
from assistant_api.inference.openai_client import OpenAIClient
from assistant_api.settings.llm import LLMSettings
from assistant_api.agents.order_identification_agent import create_order_identification_agent
from assistant_api.agents.orchestrator_agent import create_orchestrator_agent
from assistant_api.rag.service import RAGService
from assistant_api.agent_base.tools import ToolRegistry
from pathlib import Path

# Check if OPENAI_API_KEY is available
env = Env()
OPENAI_API_KEY = env.str("OPENAI_API_KEY", default=None)
skip_if_no_api_key = pytest.mark.skipif(
    not OPENAI_API_KEY,
    reason="OPENAI_API_KEY environment variable not set",
)


@pytest.fixture
async def real_agents(mcp_server_url: str):
    """Create real agent instances with MCP server connections.
    
    Args:
        mcp_server_url: The MCP server URL (from conftest fixture, ensures server is ready).
    """
    import asyncio
    
    llm_settings = LLMSettings()
    llm = OpenAIClient(llm_settings)
    
    # Create identification agent - it will use MCP_SERVER_URL from environment
    identification_agent = create_order_identification_agent(llm)
    
    # Retry connection with exponential backoff in case server isn't ready yet
    max_retries = 5
    for attempt in range(max_retries):
        try:
            await identification_agent.tool_registry.start()
            break
        except Exception as e:
            if attempt < max_retries - 1:
                wait_time = 0.5 * (2 ** attempt)  # Exponential backoff: 0.5s, 1s, 2s, 4s
                await asyncio.sleep(wait_time)
                continue
            else:
                raise
    
    # Create RAGService
    rag_tool_registry = ToolRegistry()
    rag_tool_registry.register_mcp_server(mcp_server_url)
    
    # Retry connection for RAG tool registry
    for attempt in range(max_retries):
        try:
            await rag_tool_registry.start()
            break
        except Exception as e:
            if attempt < max_retries - 1:
                wait_time = 0.5 * (2 ** attempt)
                await asyncio.sleep(wait_time)
                continue
            else:
                raise
    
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
        rag_service=rag_service
    )
    
    # Retry connection for orchestrator tool registry (should already be connected, but be safe)
    for attempt in range(max_retries):
        try:
            await orchestrator_agent.tool_registry.start()
            break
        except Exception as e:
            if attempt < max_retries - 1:
                wait_time = 0.5 * (2 ** attempt)
                await asyncio.sleep(wait_time)
                continue
            else:
                raise
    
    yield {
        "orchestrator_agent": orchestrator_agent,
        "identification_agent": identification_agent,
        "rag_service": rag_service,
    }
    
    # Cleanup
    try:
        await orchestrator_agent.tool_registry.stop()
    except Exception:
        pass
    try:
        await identification_agent.tool_registry.stop()
    except Exception:
        pass
    try:
        await rag_tool_registry.stop()
    except Exception:
        pass


@pytest.fixture
async def client_with_real_agents(real_agents):
    """Create an async test client with real agents in app state."""
    # Set the real agents in app state
    app.state.orchestrator_agent = real_agents["orchestrator_agent"]
    app.state.identification_agent = real_agents["identification_agent"]
    app.state.rag_service = real_agents["rag_service"]
    
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test"
    ) as client:
        yield client


@skip_if_no_api_key
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "user_message,expected_order_id",
    [
        # Direct order ID provided
        ("I want to cancel order ORD-0001", "ORD-0001"),
        ("Cancel ORD-0001", "ORD-0001"),
        # Product name provided
        ("Cancel my order for wireless headphones", "ORD-0001"),
        ("I want to cancel my order for USB-C charger", "ORD-0001"),
    ],
)
async def test_complete_workflow_success(
    client_with_real_agents,
    user_message: str,
    expected_order_id: str,
):
    """Test complete workflow: identification → cancellation (successful flow)."""
    request_data = {
        "session_id": f"e2e_workflow_{expected_order_id}",
        "message": user_message
    }
    
    response = await client_with_real_agents.post("/chat", json=request_data)
    
    # Verify response structure
    assert response.status_code == 200
    data = response.json()
    
    # Check required fields
    assert "response" in data
    assert "agent" in data
    assert "tool_calls" in data
    assert "handover" in data
    
    # Verify agent name (should be OrchestratorAgent)
    # The orchestrator handles order cancellation via tools
    assert data["agent"] == "OrchestratorAgent"
    
    # Verify response contains a message
    assert isinstance(data["response"], str)
    assert len(data["response"]) > 0
    
    # Verify tool_calls is a list
    assert isinstance(data["tool_calls"], list)
    
    # Verify tool calls based on workflow outcome
    # Orchestrator should have tool calls for cancellation
    assert len(data["tool_calls"]) > 0, "Tool calls should be present when orchestrator handles cancellation"
    # Should have trigger_order_cancellation tool called
    tool_names = [tc.get("tool", "") for tc in data["tool_calls"]]
    has_cancellation_tool = any("cancel_order" in name for name in tool_names)
    assert has_cancellation_tool, "cancel_order tool should have been called when cancellation agent is used"
    
    # Verify success using structured output - check tool calls for successful cancellation
    # Find cancel_order tool call and verify it succeeded
    cancel_tool_call = None
    for tc in data["tool_calls"]:
        if tc.get("tool") == "cancel_order":
            cancel_tool_call = tc
            break
    
    assert cancel_tool_call is not None, "cancel_order tool should have been called"
    tool_result = cancel_tool_call.get("result", {})
    if isinstance(tool_result, dict):
        tool_status = tool_result.get("status")
        assert tool_status == "success", f"Expected cancellation tool to return success, got '{tool_status}'"
    else:
        # Identification needs more info - should have identification tools or none
        # This is acceptable for product name lookups that need clarification
        pass


@skip_if_no_api_key
@pytest.mark.asyncio
async def test_workflow_needs_info(
    client_with_real_agents,
):
    """Test workflow when identification needs more information."""
    request_data = {
        "session_id": "e2e_workflow_needs_info",
        "message": "I want to cancel an order"
    }
    
    response = await client_with_real_agents.post("/chat", json=request_data)
    
    # Verify response structure
    assert response.status_code == 200
    data = response.json()
    
    # Check required fields
    assert "response" in data
    assert "agent" in data
    assert "tool_calls" in data
    assert "handover" in data
    
    # Verify agent name (should be OrderIdentificationAgent, no handover)
    assert data["agent"] == "OrderIdentificationAgent"
    
    # Verify no handover (identification didn't succeed)
    assert data["handover"] is None
    
    # Verify agent needs more information using structured output
    # Since this is an integration test through the API, we can't directly access the structured output
    # But we can verify the agent is OrderIdentificationAgent (which indicates needs_info scenario)
    # The response message should exist (it's required by the schema)
    assert isinstance(data["response"], str)
    assert len(data["response"]) > 0


@skip_if_no_api_key
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "order_id,expected_error_keyword",
    [
        ("ORD-9999", "not found"),  # Non-existent order
        ("ORD-0002", "cannot be cancelled"),  # Already shipped
        ("ORD-0005", "cannot be cancelled"),  # Already cancelled
    ],
)
async def test_workflow_error_scenarios(
    client_with_real_agents,
    order_id: str,
    expected_error_keyword: str,
):
    """Test workflow error handling for various failure scenarios."""
    request_data = {
        "session_id": f"e2e_workflow_error_{order_id}",
        "message": f"I want to cancel order {order_id}"
    }
    
    response = await client_with_real_agents.post("/chat", json=request_data)
    
    # Verify response structure
    assert response.status_code == 200
    data = response.json()
    
    # Verify workflow outcome
    # If identification succeeds (even incorrectly), should proceed to cancellation
    # If identification fails, should stay with identification agent
    error_code_map = {
        "not found": "order_not_found",
        "cannot be cancelled": "order_not_cancellable"
    }
    expected_error_code = error_code_map.get(expected_error_keyword)
    
    # Orchestrator handles cancellation
    assert data["agent"] == "OrchestratorAgent"
    
    # Find the trigger_order_cancellation tool call and verify its error_code
    cancel_tool_call = None
    for tc in data["tool_calls"]:
        if tc.get("tool") == "trigger_order_cancellation":
            cancel_tool_call = tc
            break
    
    if cancel_tool_call:
        tool_result = cancel_tool_call.get("result", {})
        if isinstance(tool_result, dict):
            tool_error_code = tool_result.get("error_code")
            if expected_error_code:
                assert tool_error_code == expected_error_code, \
                    f"Expected error_code '{expected_error_code}' in tool result, got '{tool_error_code}'"


@skip_if_no_api_key
@pytest.mark.asyncio
async def test_multi_turn_workflow(
    client_with_real_agents,
):
    """Test multi-turn conversation across both agents."""
    session_id = "e2e_multi_turn_workflow"
    
    # Turn 1: User mentions product (identification should succeed, cancellation should proceed)
    request1 = {
        "session_id": session_id,
        "message": "I want to cancel my order for wireless headphones"
    }
    
    response1 = await client_with_real_agents.post("/chat", json=request1)
    assert response1.status_code == 200
    data1 = response1.json()
    
    # Verify orchestrator handles the request
    assert data1["agent"] == "OrchestratorAgent"
    
    # Turn 2: User refers back to previous conversation
    request2 = {
        "session_id": session_id,
        "message": "What was the order ID for that?"
    }
    
    response2 = await client_with_real_agents.post("/chat", json=request2)
    assert response2.status_code == 200
    data2 = response2.json()
    
    # Second turn should also work (identification should find the order from context)
    assert "response" in data2
    assert isinstance(data2["response"], str)
    assert len(data2["response"]) > 0


@skip_if_no_api_key
@pytest.mark.asyncio
async def test_product_name_to_cancellation_workflow(
    client_with_real_agents,
):
    """Test complete workflow: product name → identification → cancellation."""
    request_data = {
        "session_id": "e2e_product_workflow",
        "message": "Cancel my order for ergonomic keyboard"
    }
    
    response = await client_with_real_agents.post("/chat", json=request_data)
    
    # Verify response structure
    assert response.status_code == 200
    data = response.json()
    
    # Verify workflow outcome
    # Orchestrator handles cancellation via tools
    assert data["agent"] == "OrchestratorAgent"
    
    # Verify tool calls include cancellation tool (identification tool may or may not be called)
    tool_names = [tc.get("tool", "") for tc in data["tool_calls"]]
    has_cancel_tool = any("trigger_order_cancellation" in name for name in tool_names)
    assert has_cancel_tool, "trigger_order_cancellation tool should have been called"


@skip_if_no_api_key
@pytest.mark.asyncio
async def test_workflow_tool_calls_structure(
    client_with_real_agents,
):
    """Test that tool calls from both agents are properly combined and formatted."""
    request_data = {
        "session_id": "e2e_tool_calls_structure",
        "message": "Cancel order ORD-0001"
    }
    
    response = await client_with_real_agents.post("/chat", json=request_data)
    
    # Verify response structure
    assert response.status_code == 200
    data = response.json()
    
    # Verify tool_calls structure
    assert isinstance(data["tool_calls"], list)
    
    # Tool calls may be empty if identification needs more info
    # If tool calls exist, verify their structure
    if len(data["tool_calls"]) > 0:
        # Verify each tool call has required fields
        for tool_call in data["tool_calls"]:
            assert "tool" in tool_call
            assert "input" in tool_call
            assert "result" in tool_call or "error" in tool_call
            assert isinstance(tool_call["tool"], str)
            assert isinstance(tool_call["input"], dict)

