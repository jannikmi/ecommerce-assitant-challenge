"""Unit tests for trigger_order_cancellation orchestrator tool.

These tests verify the order cancellation workflow including:
- Validation of required dependencies
- Direct cancellation with order_id
- Automatic order identification before cancellation
- Error handling for identification failures
- Error handling for cancellation failures
- Various response formats from MCP tools
"""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock
from typing import Optional

from assistant_api.agents.orchestrator_tools import trigger_order_cancellation
from assistant_api.agent_base.core import Agent, AgentResponse
from assistant_api.schemas.order_identification import OrderIdentificationResponse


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
    order_id: Optional[str] = None,
    message: str = "",
    error_code: Optional[str] = None,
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
        agent_name="OrderIdentificationAgent",
        tool_calls=[],
    )


def _create_cancellation_result(
    status: str,
    message: str,
    error_code: Optional[str] = None,
    as_string: bool = False,
) -> dict | str:
    """Helper to create cancellation result from MCP tool."""
    result = {
        "status": status,
        "message": message,
    }
    if error_code:
        result["error_code"] = error_code
    
    if as_string:
        return json.dumps(result)
    return result


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "identification_agent, tool_registry, expected_error",
    [
        (None, MagicMock(), ValueError),
        (MagicMock(), None, ValueError),
        (None, None, ValueError),
    ],
)
async def test_trigger_cancellation_missing_dependencies(
    identification_agent,
    tool_registry,
    expected_error,
):
    """Test that ValueError is raised when required dependencies are missing."""
    with pytest.raises(expected_error) as exc_info:
        await trigger_order_cancellation(
            session_id=SESSION_ID,
            user_id=USER_ID,
            identification_agent=identification_agent,
            tool_registry=tool_registry,
        )
    
    assert "required" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_trigger_cancellation_with_order_id_success(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test successful cancellation when order_id is provided directly."""
    cancellation_result = _create_cancellation_result(
        status="success",
        message=f"Order {ORDER_ID} has been cancelled.",
    )
    mock_tool_registry.execute_tool.return_value = cancellation_result
    
    result_str = await trigger_order_cancellation(
        session_id=SESSION_ID,
        user_id=USER_ID,
        order_id=ORDER_ID,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    # Verify identification agent was not called
    mock_identification_agent.run.assert_not_called()
    
    # Verify cancellation tool was called with correct parameters
    mock_tool_registry.execute_tool.assert_called_once_with(
        "cancel_order",
        {"input": {"order_id": ORDER_ID}},
    )
    
    # Verify result
    result = json.loads(result_str)
    assert result["status"] == "success"
    assert result["order_id"] == ORDER_ID
    assert ORDER_ID in result["message"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cancellation_result_format",
    [
        "dict",
        "string",
    ],
)
async def test_trigger_cancellation_handles_different_response_formats(
    mock_identification_agent,
    mock_tool_registry,
    cancellation_result_format,
):
    """Test that cancellation handles both dict and string response formats."""
    as_string = cancellation_result_format == "string"
    cancellation_result = _create_cancellation_result(
        status="success",
        message=f"Order {ORDER_ID} has been cancelled.",
        as_string=as_string,
    )
    mock_tool_registry.execute_tool.return_value = cancellation_result
    
    result_str = await trigger_order_cancellation(
        session_id=SESSION_ID,
        user_id=USER_ID,
        order_id=ORDER_ID,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    assert result["status"] == "success"
    assert result["order_id"] == ORDER_ID


@pytest.mark.asyncio
async def test_trigger_cancellation_with_product_name_identifies_then_cancels(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that cancellation identifies order by product_name, then cancels."""
    # Mock identification response
    identification_response = _create_identification_response(
        status="success",
        order_id=ORDER_ID,
        message=f"Order {ORDER_ID} identified.",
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
    
    # Verify identification was called
    mock_identification_agent.run.assert_called_once()
    call_kwargs = mock_identification_agent.run.call_args.kwargs
    assert call_kwargs["session_id"] == SESSION_ID
    assert PRODUCT_NAME in call_kwargs["task_input"]
    
    # Verify cancellation was called with identified order_id
    mock_tool_registry.execute_tool.assert_called_once_with(
        "cancel_order",
        {"input": {"order_id": ORDER_ID}},
    )
    
    # Verify result
    result = json.loads(result_str)
    assert result["status"] == "success"
    assert result["order_id"] == ORDER_ID


@pytest.mark.asyncio
async def test_trigger_cancellation_without_product_name_identifies_then_cancels(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that cancellation identifies order without product_name, then cancels."""
    identification_response = _create_identification_response(
        status="success",
        order_id=ORDER_ID,
        message=f"Order {ORDER_ID} identified.",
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
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    # Verify identification was called with generic task input
    call_kwargs = mock_identification_agent.run.call_args.kwargs
    assert "Find my order" == call_kwargs["task_input"]
    
    # Verify result
    result = json.loads(result_str)
    assert result["status"] == "success"
    assert result["order_id"] == ORDER_ID


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "identification_status, identification_order_id, identification_message, identification_error_code, expected_result_status, expected_error_code",
    [
        ("error", None, "Order not found", "order_not_found", "error", "order_not_found"),
        ("needs_info", None, "Please provide order ID", None, "error", None),
        ("success", None, "Order identified but no order_id", None, "error", None),
    ],
)
async def test_trigger_cancellation_identification_failures(
    mock_identification_agent,
    mock_tool_registry,
    identification_status,
    identification_order_id,
    identification_message,
    identification_error_code,
    expected_result_status,
    expected_error_code,
):
    """Test that identification failures are handled correctly."""
    identification_response = _create_identification_response(
        status=identification_status,
        order_id=identification_order_id,
        message=identification_message,
        error_code=identification_error_code,
    )
    mock_identification_agent.run.return_value = identification_response
    
    result_str = await trigger_order_cancellation(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    # Verify cancellation was not called
    mock_tool_registry.execute_tool.assert_not_called()
    
    # Verify error result
    result = json.loads(result_str)
    assert result["status"] == expected_result_status
    if expected_error_code:
        assert result.get("error_code") == expected_error_code
    assert identification_message in result["message"] or "Failed to identify" in result["message"]


@pytest.mark.asyncio
async def test_trigger_cancellation_identification_exception(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that exceptions during identification are handled gracefully."""
    mock_identification_agent.run.side_effect = Exception("Network error")
    
    result_str = await trigger_order_cancellation(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    # Verify cancellation was not called
    mock_tool_registry.execute_tool.assert_not_called()
    
    # Verify error result
    result = json.loads(result_str)
    assert result["status"] == "error"
    assert "Failed to identify order" in result["message"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cancellation_status, cancellation_message, cancellation_error_code",
    [
        ("error", "Order cannot be cancelled because it is too old", "order_not_cancellable"),
        ("error", "Order not found", "order_not_found"),
        ("error", "Unknown error occurred", None),
    ],
)
async def test_trigger_cancellation_cancellation_failures(
    mock_identification_agent,
    mock_tool_registry,
    cancellation_status,
    cancellation_message,
    cancellation_error_code,
):
    """Test that cancellation failures are handled correctly."""
    cancellation_result = _create_cancellation_result(
        status=cancellation_status,
        message=cancellation_message,
        error_code=cancellation_error_code,
    )
    mock_tool_registry.execute_tool.return_value = cancellation_result
    
    result_str = await trigger_order_cancellation(
        session_id=SESSION_ID,
        user_id=USER_ID,
        order_id=ORDER_ID,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    assert result["status"] == cancellation_status
    assert result["order_id"] == ORDER_ID
    assert cancellation_message in result["message"]
    if cancellation_error_code:
        assert result.get("error_code") == cancellation_error_code


@pytest.mark.asyncio
async def test_trigger_cancellation_cancellation_exception(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that exceptions during cancellation are handled gracefully."""
    mock_tool_registry.execute_tool.side_effect = Exception("MCP server error")
    
    result_str = await trigger_order_cancellation(
        session_id=SESSION_ID,
        user_id=USER_ID,
        order_id=ORDER_ID,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    assert result["status"] == "error"
    assert result["order_id"] == ORDER_ID
    assert "Failed to cancel order" in result["message"]


@pytest.mark.asyncio
async def test_trigger_cancellation_preserves_error_code_from_mcp(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that error_code from MCP cancellation response is preserved."""
    cancellation_result = _create_cancellation_result(
        status="error",
        message="Order cannot be cancelled",
        error_code="order_not_cancellable",
    )
    mock_tool_registry.execute_tool.return_value = cancellation_result
    
    result_str = await trigger_order_cancellation(
        session_id=SESSION_ID,
        user_id=USER_ID,
        order_id=ORDER_ID,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    assert result.get("error_code") == "order_not_cancellable"


@pytest.mark.asyncio
async def test_trigger_cancellation_handles_missing_fields_in_response(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that cancellation handles MCP responses with missing fields gracefully."""
    # Response missing status or message
    incomplete_result = {"status": "success"}  # Missing message
    mock_tool_registry.execute_tool.return_value = incomplete_result
    
    result_str = await trigger_order_cancellation(
        session_id=SESSION_ID,
        user_id=USER_ID,
        order_id=ORDER_ID,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    assert result["status"] == "success"  # Uses default or provided value
    assert result["order_id"] == ORDER_ID
    # Should have a message (either from response or default)
    assert "message" in result


