"""Unit tests for handover tracking in orchestrator tools.

These tests verify the handover tracking functionality including:
- Handover chain building when orchestrator tools call other agents
- Nested tool calls collection from agent chains
- Handover information in tool results
- Helper functions for handover management
"""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock

from assistant_api.agents.orchestrator_tools import (
    trigger_order_cancellation,
    get_order_tracking,
    _add_handover_to_result,
    _extend_handover_chain,
    _identify_order_if_needed,
)
from assistant_api.agent_base.core import Agent, AgentResponse
from assistant_api.schemas.order_identification import OrderIdentificationResponse, OrderIdentificationInput


# Test constants
SESSION_ID: str = "test_session_123"
USER_ID: str = "user123"
ORDER_ID: str = "ORD-1234"
PRODUCT_NAME: str = "wireless headphones"


@pytest.fixture
def mock_identification_agent():
    """Create a mock OrderIdentificationAgent."""
    agent = MagicMock(spec=Agent)
    agent.run = AsyncMock()
    return agent


@pytest.fixture
def mock_tool_registry():
    """Create a mock ToolRegistry."""
    registry = MagicMock()
    registry.execute_tool = AsyncMock()
    return registry


def _create_identification_response(
    status: str,
    order_id: str | None = None,
    message: str = "",
    error_code: str | None = None,
    agent_name: str = "OrderIdentificationAgent",
    tool_calls: list[dict] | None = None,
    handover: str | None = None,
) -> AgentResponse:
    """Helper to create OrderIdentificationResponse wrapped in AgentResponse."""
    response_data = OrderIdentificationResponse(
        status=status,
        message=message,
        order_id=order_id,
        error_code=error_code,
    )
    return AgentResponse(
        response_data=response_data,
        agent_name=agent_name,
        tool_calls=tool_calls or [],
        handover=handover,
    )


def _create_cancellation_result(
    status: str,
    message: str,
    error_code: str | None = None,
) -> dict:
    """Helper to create cancellation result from MCP tool."""
    result = {
        "status": status,
        "message": message,
    }
    if error_code:
        result["error_code"] = error_code
    return result


@pytest.mark.asyncio
async def test_trigger_cancellation_tracks_handover_when_identifying(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that handover is tracked when identification agent is called."""
    # Mock identification response with tool calls
    identification_tool_calls = [
        {"tool": "list_orders", "input": {"user_id": USER_ID}, "result": [ORDER_ID]}
    ]
    identification_response = _create_identification_response(
        status="success",
        order_id=ORDER_ID,
        message=f"Order {ORDER_ID} identified.",
        tool_calls=identification_tool_calls,
    )
    mock_identification_agent.run.return_value = identification_response
    
    # Mock cancellation response
    cancellation_result = _create_cancellation_result(
        status="success",
        message=f"Order {ORDER_ID} has been cancelled.",
    )
    mock_tool_registry.execute_tool.return_value = cancellation_result
    
    result_str = await trigger_order_cancellation(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    
    # Verify handover chain includes identification agent
    assert "_handover" in result
    assert result["_handover"] == "OrderIdentificationAgent"
    
    # Verify nested tool calls are included
    assert "_nested_tool_calls" in result
    assert len(result["_nested_tool_calls"]) == 2  # identification tool + cancel_order
    
    # Verify identification agent's tool calls are included
    nested_tool_names = [tc.get("tool") for tc in result["_nested_tool_calls"]]
    assert "list_orders" in nested_tool_names
    assert "cancel_order" in nested_tool_names


@pytest.mark.asyncio
async def test_trigger_cancellation_tracks_handover_chain(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that handover chain is built correctly when identification agent has its own handover."""
    # Mock identification response with handover chain
    identification_response = _create_identification_response(
        status="success",
        order_id=ORDER_ID,
        message=f"Order {ORDER_ID} identified.",
        handover="OrderCancellationAgent",
    )
    mock_identification_agent.run.return_value = identification_response
    
    cancellation_result = _create_cancellation_result(
        status="success",
        message=f"Order {ORDER_ID} has been cancelled.",
    )
    mock_tool_registry.execute_tool.return_value = cancellation_result
    
    result_str = await trigger_order_cancellation(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    
    # Verify handover chain includes both agents
    assert "_handover" in result
    # Chain should be: OrderIdentificationAgent → OrderCancellationAgent
    assert "OrderIdentificationAgent" in result["_handover"]
    assert "OrderCancellationAgent" in result["_handover"]
    assert " → " in result["_handover"]


@pytest.mark.asyncio
async def test_trigger_cancellation_includes_mcp_tool_calls_in_nested(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that MCP tool calls (cancel_order) are included in nested tool calls when identification is needed."""
    # When order_id is provided, there's no handover chain, so nested tool calls aren't included
    # This test verifies that when identification is needed, MCP calls are tracked
    identification_response = _create_identification_response(
        status="success",
        order_id=ORDER_ID,
        message=f"Order {ORDER_ID} identified.",
        tool_calls=[{"tool": "list_orders", "input": {}, "result": {}}],
    )
    mock_identification_agent.run.return_value = identification_response
    
    cancellation_result = _create_cancellation_result(
        status="success",
        message=f"Order {ORDER_ID} has been cancelled.",
    )
    mock_tool_registry.execute_tool.return_value = cancellation_result
    
    result_str = await trigger_order_cancellation(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,  # Trigger identification
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    
    # Verify cancel_order is in nested tool calls (when handover chain exists)
    assert "_nested_tool_calls" in result
    nested_tool_names = [tc.get("tool") for tc in result["_nested_tool_calls"]]
    assert "cancel_order" in nested_tool_names
    assert "list_orders" in nested_tool_names
    
    # Find cancel_order tool call and verify its structure
    cancel_tool_call = next(
        (tc for tc in result["_nested_tool_calls"] if tc.get("tool") == "cancel_order"),
        None
    )
    assert cancel_tool_call is not None
    assert "input" in cancel_tool_call
    assert "result" in cancel_tool_call
    assert cancel_tool_call["input"]["input"]["order_id"] == ORDER_ID


@pytest.mark.asyncio
async def test_trigger_cancellation_handover_on_identification_error(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that handover is tracked even when identification fails."""
    identification_tool_calls = [
        {"tool": "list_orders", "input": {"user_id": USER_ID}, "result": []}
    ]
    identification_response = _create_identification_response(
        status="error",
        order_id=None,
        message="Order not found",
        error_code="order_not_found",
        tool_calls=identification_tool_calls,
    )
    mock_identification_agent.run.return_value = identification_response
    
    result_str = await trigger_order_cancellation(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    
    # Verify handover is still tracked even on error
    assert "_handover" in result
    assert result["_handover"] == "OrderIdentificationAgent"
    
    # Verify nested tool calls are included
    assert "_nested_tool_calls" in result
    assert len(result["_nested_tool_calls"]) == 1  # Only identification tool call


@pytest.mark.asyncio
async def test_get_order_tracking_tracks_handover(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that get_order_tracking tracks handover when identification is needed."""
    from assistant_api.agents.orchestrator_tools import get_order_tracking
    
    identification_response = _create_identification_response(
        status="success",
        order_id=ORDER_ID,
        message=f"Order {ORDER_ID} identified.",
        tool_calls=[{"tool": "list_orders", "input": {"user_id": USER_ID}, "result": [ORDER_ID]}],
    )
    mock_identification_agent.run.return_value = identification_response
    
    tracking_data = {
        "estimated_delivery_date": "2024-01-15",
        "shipping_status": "in_transit",
    }
    mock_tool_registry.execute_tool.return_value = json.dumps(tracking_data)
    
    result_str = await get_order_tracking(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    
    # Verify handover chain
    assert "_handover" in result
    assert result["_handover"] == "OrderIdentificationAgent"
    
    # Verify nested tool calls include both identification and tracking
    assert "_nested_tool_calls" in result
    nested_tool_names = [tc.get("tool") for tc in result["_nested_tool_calls"]]
    assert "list_orders" in nested_tool_names
    assert "read_order_tracking_resource" in nested_tool_names


@pytest.mark.asyncio
async def test_get_order_tracking_includes_mcp_tool_calls(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that MCP tool calls (read_order_tracking_resource) are included in nested tool calls when identification is needed."""
    from assistant_api.agents.orchestrator_tools import get_order_tracking
    
    # When order_id is provided, there's no handover chain, so nested tool calls aren't included
    # This test verifies that when identification is needed, MCP calls are tracked
    identification_response = _create_identification_response(
        status="success",
        order_id=ORDER_ID,
        message=f"Order {ORDER_ID} identified.",
        tool_calls=[{"tool": "list_orders", "input": {}, "result": {}}],
    )
    mock_identification_agent.run.return_value = identification_response
    
    tracking_data = {
        "estimated_delivery_date": "2024-01-15",
        "shipping_status": "in_transit",
    }
    mock_tool_registry.execute_tool.return_value = json.dumps(tracking_data)
    
    result_str = await get_order_tracking(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,  # Trigger identification
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    
    # Verify read_order_tracking_resource is in nested tool calls (when handover chain exists)
    assert "_nested_tool_calls" in result
    nested_tool_names = [tc.get("tool") for tc in result["_nested_tool_calls"]]
    assert "read_order_tracking_resource" in nested_tool_names
    assert "list_orders" in nested_tool_names


def test_add_handover_to_result_with_chain():
    """Test _add_handover_to_result helper function with handover chain."""
    result = {"status": "success", "message": "Done"}
    handover_chain = ["OrderIdentificationAgent", "OrderCancellationAgent"]
    nested_tool_calls = [{"tool": "list_orders", "input": {}, "result": {}}]
    
    _add_handover_to_result(result, handover_chain, nested_tool_calls)
    
    assert result["_handover"] == "OrderIdentificationAgent → OrderCancellationAgent"
    assert result["_nested_tool_calls"] == nested_tool_calls


def test_add_handover_to_result_without_chain():
    """Test _add_handover_to_result helper function without handover chain."""
    result = {"status": "success", "message": "Done"}
    handover_chain = []
    nested_tool_calls = []
    
    _add_handover_to_result(result, handover_chain, nested_tool_calls)
    
    # Should not add handover fields if chain is empty
    assert "_handover" not in result
    assert "_nested_tool_calls" not in result


def test_extend_handover_chain_single_agent():
    """Test _extend_handover_chain with single agent."""
    handover_chain = []
    
    _extend_handover_chain(handover_chain, "OrderIdentificationAgent")
    
    assert handover_chain == ["OrderIdentificationAgent"]


def test_extend_handover_chain_multiple_agents():
    """Test _extend_handover_chain with chain of agents."""
    handover_chain = []
    
    _extend_handover_chain(handover_chain, "OrderIdentificationAgent → OrderCancellationAgent")
    
    assert handover_chain == ["OrderIdentificationAgent", "OrderCancellationAgent"]


def test_extend_handover_chain_appends_to_existing():
    """Test _extend_handover_chain appends to existing chain."""
    handover_chain = ["OrchestratorAgent"]
    
    _extend_handover_chain(handover_chain, "OrderIdentificationAgent → OrderCancellationAgent")
    
    assert handover_chain == [
        "OrchestratorAgent",
        "OrderIdentificationAgent",
        "OrderCancellationAgent",
    ]


@pytest.mark.asyncio
async def test_identify_order_if_needed_with_order_id():
    """Test _identify_order_if_needed skips identification when order_id is provided."""
    mock_agent = MagicMock()
    handover_chain = []
    nested_tool_calls = []
    
    order_id, error_result = await _identify_order_if_needed(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,
        order_id=ORDER_ID,
        identification_agent=mock_agent,
        handover_chain=handover_chain,
        nested_tool_calls=nested_tool_calls,
    )
    
    assert order_id == ORDER_ID
    assert error_result is None
    mock_agent.run.assert_not_called()
    assert len(handover_chain) == 0
    assert len(nested_tool_calls) == 0


@pytest.mark.asyncio
async def test_identify_order_if_needed_calls_agent():
    """Test _identify_order_if_needed calls identification agent when order_id is missing."""
    mock_agent = MagicMock()
    identification_response = _create_identification_response(
        status="success",
        order_id=ORDER_ID,
        message=f"Order {ORDER_ID} identified.",
        tool_calls=[{"tool": "list_orders", "input": {}, "result": {}}],
    )
    mock_agent.run = AsyncMock(return_value=identification_response)
    
    handover_chain = []
    nested_tool_calls = []
    
    order_id, error_result = await _identify_order_if_needed(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,
        order_id=None,
        identification_agent=mock_agent,
        handover_chain=handover_chain,
        nested_tool_calls=nested_tool_calls,
    )
    
    assert order_id == ORDER_ID
    assert error_result is None
    mock_agent.run.assert_called_once()
    assert handover_chain == ["OrderIdentificationAgent"]
    assert len(nested_tool_calls) == 1


@pytest.mark.asyncio
async def test_identify_order_if_needed_tracks_handover_chain():
    """Test _identify_order_if_needed tracks handover chain from identification agent."""
    mock_agent = MagicMock()
    identification_response = _create_identification_response(
        status="success",
        order_id=ORDER_ID,
        message=f"Order {ORDER_ID} identified.",
        handover="OrderCancellationAgent",
    )
    mock_agent.run = AsyncMock(return_value=identification_response)
    
    handover_chain = []
    nested_tool_calls = []
    
    order_id, error_result = await _identify_order_if_needed(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=None,
        order_id=None,
        identification_agent=mock_agent,
        handover_chain=handover_chain,
        nested_tool_calls=nested_tool_calls,
    )
    
    assert order_id == ORDER_ID
    assert error_result is None
    # Should include both identification agent and its handover
    assert "OrderIdentificationAgent" in handover_chain
    assert "OrderCancellationAgent" in handover_chain


@pytest.mark.asyncio
async def test_identify_order_if_needed_returns_error_on_failure():
    """Test _identify_order_if_needed returns error result when identification fails."""
    mock_agent = MagicMock()
    identification_response = _create_identification_response(
        status="error",
        order_id=None,
        message="Order not found",
        error_code="order_not_found",
    )
    mock_agent.run = AsyncMock(return_value=identification_response)
    
    handover_chain = []
    nested_tool_calls = []
    
    order_id, error_result = await _identify_order_if_needed(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,
        order_id=None,
        identification_agent=mock_agent,
        handover_chain=handover_chain,
        nested_tool_calls=nested_tool_calls,
    )
    
    assert order_id is None
    assert error_result is not None
    assert error_result["status"] == "error"
    assert error_result["message"] == "Order not found"
    assert error_result["error_code"] == "order_not_found"
    # Handover should still be tracked
    assert "_handover" in error_result
    assert "_nested_tool_calls" in error_result

