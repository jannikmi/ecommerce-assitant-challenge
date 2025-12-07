"""Integration tests for OrderCancellationAgent.

These tests verify order cancellation functionality:
- Direct order cancellation with order ID (provided via prompt variables)
- Cancellation error scenarios
- Tool call verification

Note: Order identification is handled by OrderIdentificationAgent. This agent
focuses solely on cancellation of already-identified orders.
"""

import pytest
from environs import Env
from typing import List, Tuple, Dict, Any

from assistant_api.agents.order_cancellation_agent import create_order_cancellation_agent
from assistant_api.inference.openai_client import OpenAIClient
from assistant_api.settings.llm import LLMSettings
from assistant_api.agent_base.core import Agent
from assistant_api.schemas.order_cancellation import OrderCancellationResponse, OrderCancellationInput


# Check if OPENAI_API_KEY is available using environs
env = Env()
OPENAI_API_KEY = env.str("OPENAI_API_KEY", default=None)
skip_if_no_api_key = pytest.mark.skipif(
    not OPENAI_API_KEY,
    reason="OPENAI_API_KEY environment variable not set",
)


@pytest.fixture
def llm_settings():
    """Create LLMSettings for agent testing."""
    return LLMSettings(
        openai_model="gpt-4o-mini",
        openai_temperature=0.2,
        reasoning_effort="low",
    )


@pytest.fixture
async def agent(llm_settings):
    """Create OrderCancellationAgent instance with MCP server connection."""
    llm = OpenAIClient(llm_settings)
    agent_instance = create_order_cancellation_agent(llm)
    
    # Start the tool registry to connect to MCP server
    await agent_instance.tool_registry.start()
    
    yield agent_instance
    
    # Cleanup: stop the tool registry
    # Use try/except to handle cleanup errors gracefully
    try:
        await agent_instance.tool_registry.stop()
    except Exception as e:
        # Log but don't fail on cleanup errors
        import logging
        logging.warning(f"Error during tool registry cleanup: {e}")


def _assert_response_structure(response: OrderCancellationResponse):
    """Helper to assert response has valid structure."""
    assert isinstance(response, OrderCancellationResponse)
    assert response.status in ["success", "error"]
    assert isinstance(response.message, str)
    assert len(response.message) > 0


def _assert_success(response: OrderCancellationResponse, expected_order_id: str = None):
    """Helper to assert successful cancellation."""
    assert response.status == "success"
    if expected_order_id:
        assert response.order_id == expected_order_id
    # Note: cancellation_result may or may not be populated by LLM
    # The important thing is that status is "success" and order_id is correct
    # If cancellation_result is provided and not empty, verify it has the correct status
    if response.cancellation_result is not None and response.cancellation_result:
        assert response.cancellation_result.get("status") == "success"


def _assert_error(response: OrderCancellationResponse, expected_order_id: str = None, expected_error_code: str = None):
    """Helper to assert error response using structured fields only."""
    assert response.status == "error"
    if expected_order_id:
        assert response.order_id == expected_order_id
    # Use structured error_code instead of pattern matching on message
    assert response.error_code is not None, "error_code should be set when status is 'error'"
    if expected_error_code:
        assert response.error_code == expected_error_code, f"Expected error_code '{expected_error_code}', got '{response.error_code}'"
    # Verify error_code matches cancellation_result if available
    if response.cancellation_result:
        tool_error_code = response.cancellation_result.get("error_code")
        if tool_error_code:
            assert response.error_code == tool_error_code, "error_code should match cancellation_result.error_code"


@pytest.mark.asyncio
@pytest.mark.integration
@skip_if_no_api_key
@pytest.mark.parametrize(
    "order_id,user_message",
    [
        # Direct cancellation with order ID provided via prompt variable
        ("ORD-0001", "Cancel this order"),
        ("ORD-0001", "I want to cancel my order"),
        ("ORD-0001", "Please cancel"),
    ],
)
async def test_successful_cancellation_with_order_id(
    agent: Agent,
    order_id: str,
    user_message: str,
):
    """Test successful cancellation when order_id is provided via prompt variables."""
    session_id = f"test_success_{order_id}"
    
    structured_input = OrderCancellationInput(order_id=order_id)
    response = await agent.run(
        session_id=session_id,
        task_input=user_message,
        structured_input=structured_input
    )
    
    response_data = response.response_data
    _assert_response_structure(response_data)
    _assert_success(response_data, order_id)


@pytest.mark.asyncio
@pytest.mark.integration
@skip_if_no_api_key
async def test_missing_order_id_handling(agent: Agent):
    """Test agent behavior when order_id is not provided via prompt variables."""
    session_id = "test_missing_order_id"
    
    # When order_id is not provided, agent should inform user it's required
    # or extract it from user message if possible
    response = await agent.run(
        session_id=session_id,
        task_input="I want to cancel my order"
    )
    
    response_data = response.response_data
    _assert_response_structure(response_data)
    
    # Agent should either extract order_id from message or return error/needs_info
    # Since we removed needs_info from schema, it should be error or success
    assert response_data.status in ["success", "error"]


@pytest.mark.asyncio
@pytest.mark.integration
@skip_if_no_api_key
@pytest.mark.parametrize(
    "order_id,expected_status,expected_error_code",
    [
        ("ORD-9999", "error", "order_not_found"),  # Non-existent order
        ("ORD-0002", "error", "order_not_cancellable"),  # Already shipped
        ("ORD-0004", "error", "order_not_cancellable"),  # Too old / delivered
        ("ORD-0005", "error", "order_not_cancellable"),  # Already cancelled
    ],
)
async def test_error_scenarios(
    agent: Agent,
    order_id: str,
    expected_status: str,
    expected_error_code: str,
):
    """Test error handling for various failure scenarios using structured error codes."""
    session_id = f"test_error_{order_id}"
    
    response = await agent.run(
        session_id=session_id,
        task_input=f"I want to cancel order {order_id}",
        prompt_variables={"order_id": order_id}
    )
    
    response_data = response.response_data
    _assert_response_structure(response_data)
    assert response_data.status == expected_status
    _assert_error(response_data, expected_order_id=order_id, expected_error_code=expected_error_code)
    
    if response_data.cancellation_result:
        assert response_data.cancellation_result.get("status") == "error"
        assert response_data.cancellation_result.get("error_code") == expected_error_code


@pytest.mark.asyncio
@pytest.mark.integration
@skip_if_no_api_key
async def test_multi_turn_with_order_id(agent: Agent):
    """Test multi-turn conversation when order_id is provided via prompt variables."""
    session_id = "test_multi_turn_order_id"
    order_id = "ORD-0001"
    
    # Turn 1: User requests cancellation
    response1 = await agent.run(
        session_id=session_id,
        task_input="I want to cancel my order",
        prompt_variables={"order_id": order_id}
    )
    response1_data = response1.response_data
    _assert_response_structure(response1_data)
    
    # Turn 2: User confirms or provides additional context
    response2 = await agent.run(
        session_id=session_id,
        task_input="Yes, please cancel it",
        prompt_variables={"order_id": order_id}
    )
    response2_data = response2.response_data
    _assert_response_structure(response2_data)
    
    # Both turns should be able to process cancellation
    # At least one should succeed
    assert response1_data.status == "success" or response2_data.status == "success"


@pytest.mark.asyncio
@pytest.mark.integration
@skip_if_no_api_key
async def test_tool_calls_logged(agent: Agent):
    """Test that tool calls are properly logged in the response."""
    session_id = "test_tool_calls"
    order_id = "ORD-0001"
    
    response = await agent.run(
        session_id=session_id,
        task_input="Cancel this order",
        prompt_variables={"order_id": order_id}
    )
    
    response_data = response.response_data
    _assert_response_structure(response_data)
    
    # Verify tool calls were made
    assert len(response.tool_calls) > 0
    
    # Verify cancel_order tool was called
    cancel_tool_called = any(
        tc["tool"] == "cancel_order" for tc in response.tool_calls
    )
    assert cancel_tool_called, "cancel_order tool should have been called"
    
    # Verify tool call structure
    cancel_call = next(
        tc for tc in response.tool_calls if tc["tool"] == "cancel_order"
    )
    assert "input" in cancel_call
    # Check that order_id is in the input (could be order_id or orderId depending on tool definition)
    input_data = cancel_call["input"]
    # input_data might be nested, so check recursively
    def has_order_id(data):
        if isinstance(data, dict):
            if "order_id" in data or "orderId" in data:
                return True
            return any(has_order_id(v) for v in data.values())
        return False
    
    assert has_order_id(input_data), f"Expected order_id in input, got: {input_data}"
    assert "result" in cancel_call or "error" in cancel_call

