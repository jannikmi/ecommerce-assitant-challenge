"""Unit tests for get_order_tracking orchestrator tool.

These tests verify the order tracking workflow including:
- Validation of required dependencies
- Direct tracking with order_id
- Automatic order identification before tracking
- Error handling for identification failures
- Error handling for tracking failures
- Various response formats from MCP resources
"""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock
from typing import Optional
from datetime import datetime, timedelta

from assistant_api.agents.orchestrator_tools import get_order_tracking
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


def _create_tracking_data(
    order_id: str = ORDER_ID,
    user_id: str = USER_ID,
    shipping_status: str = "pending",
    estimated_delivery_date: Optional[datetime] = None,
    order_date: Optional[datetime] = None,
    as_string: bool = False,
) -> dict | str:
    """Helper to create tracking data from MCP resource."""
    if estimated_delivery_date is None:
        estimated_delivery_date = datetime.now() + timedelta(days=5)
    if order_date is None:
        order_date = datetime.now() - timedelta(days=1)
    
    tracking_data = {
        "order_id": order_id,
        "user_id": user_id,
        "estimated_delivery_date": estimated_delivery_date.isoformat(),
        "shipping_status": shipping_status,
        "order_date": order_date.isoformat(),
    }
    
    if as_string:
        return json.dumps(tracking_data)
    return tracking_data


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "identification_agent, tool_registry, expected_error",
    [
        (None, MagicMock(), ValueError),
        (MagicMock(), None, ValueError),
        (None, None, ValueError),
    ],
)
async def test_get_tracking_missing_dependencies(
    identification_agent,
    tool_registry,
    expected_error,
):
    """Test that ValueError is raised when required dependencies are missing."""
    with pytest.raises(expected_error) as exc_info:
        await get_order_tracking(
            session_id=SESSION_ID,
            user_id=USER_ID,
            identification_agent=identification_agent,
            tool_registry=tool_registry,
        )
    
    assert "required" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_get_tracking_with_order_id_success(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test successful tracking when order_id is provided directly."""
    tracking_data = _create_tracking_data()
    mock_tool_registry.execute_tool.return_value = tracking_data
    
    result_str = await get_order_tracking(
        session_id=SESSION_ID,
        user_id=USER_ID,
        order_id=ORDER_ID,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    # Verify identification agent was not called
    mock_identification_agent.run.assert_not_called()
    
    # Verify tracking resource was called with correct parameters
    mock_tool_registry.execute_tool.assert_called_once_with(
        "read_order_tracking_resource",
        {"user_id": USER_ID, "order_id": ORDER_ID},
    )
    
    # Verify result
    result = json.loads(result_str)
    assert result["status"] == "success"
    assert result["order_id"] == ORDER_ID
    assert "tracking" in result
    assert result["tracking"]["order_id"] == ORDER_ID


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "tracking_result_format",
    [
        "dict",
        "string",
    ],
)
async def test_get_tracking_handles_different_response_formats(
    mock_identification_agent,
    mock_tool_registry,
    tracking_result_format,
):
    """Test that tracking handles both dict and string response formats."""
    as_string = tracking_result_format == "string"
    tracking_data = _create_tracking_data(as_string=as_string)
    mock_tool_registry.execute_tool.return_value = tracking_data
    
    result_str = await get_order_tracking(
        session_id=SESSION_ID,
        user_id=USER_ID,
        order_id=ORDER_ID,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    assert result["status"] == "success"
    assert result["order_id"] == ORDER_ID
    assert "tracking" in result


@pytest.mark.asyncio
async def test_get_tracking_with_product_name_identifies_then_tracks(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that tracking identifies order by product_name, then retrieves tracking."""
    # Mock identification response
    identification_response = _create_identification_response(
        status="success",
        order_id=ORDER_ID,
        message=f"Order {ORDER_ID} identified.",
    )
    mock_identification_agent.run.return_value = identification_response
    
    # Mock tracking response
    tracking_data = _create_tracking_data()
    mock_tool_registry.execute_tool.return_value = tracking_data
    
    result_str = await get_order_tracking(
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
    
    # Verify tracking was called with identified order_id
    mock_tool_registry.execute_tool.assert_called_once_with(
        "read_order_tracking_resource",
        {"user_id": USER_ID, "order_id": ORDER_ID},
    )
    
    # Verify result
    result = json.loads(result_str)
    assert result["status"] == "success"
    assert result["order_id"] == ORDER_ID
    assert "tracking" in result


@pytest.mark.asyncio
async def test_get_tracking_without_product_name_identifies_then_tracks(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that tracking identifies order without product_name, then retrieves tracking."""
    identification_response = _create_identification_response(
        status="success",
        order_id=ORDER_ID,
        message=f"Order {ORDER_ID} identified.",
    )
    mock_identification_agent.run.return_value = identification_response
    
    tracking_data = _create_tracking_data()
    mock_tool_registry.execute_tool.return_value = tracking_data
    
    result_str = await get_order_tracking(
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
    assert "tracking" in result


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "identification_status, identification_order_id, identification_message, identification_error_code, expected_result_status, expected_error_code",
    [
        ("error", None, "Order not found", "order_not_found", "error", "order_not_found"),
        ("needs_info", None, "Please provide order ID", None, "error", None),
        ("success", None, "Order identified but no order_id", None, "error", None),
    ],
)
async def test_get_tracking_identification_failures(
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
    
    result_str = await get_order_tracking(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    # Verify tracking was not called
    mock_tool_registry.execute_tool.assert_not_called()
    
    # Verify error result
    result = json.loads(result_str)
    assert result["status"] == expected_result_status
    if expected_error_code:
        assert result.get("error_code") == expected_error_code
    assert identification_message in result["message"] or "Failed to identify" in result["message"]


@pytest.mark.asyncio
async def test_get_tracking_identification_exception(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that exceptions during identification are handled gracefully."""
    mock_identification_agent.run.side_effect = Exception("Network error")
    
    result_str = await get_order_tracking(
        session_id=SESSION_ID,
        user_id=USER_ID,
        product_name=PRODUCT_NAME,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    # Verify tracking was not called
    mock_tool_registry.execute_tool.assert_not_called()
    
    # Verify error result
    result = json.loads(result_str)
    assert result["status"] == "error"
    assert "Failed to identify order" in result["message"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "tracking_result, expected_status, expected_message_contains",
    [
        (None, "error", "not found"),
        ("null", "error", "not found"),
        ({}, "error", "not found"),
    ],
)
async def test_get_tracking_order_not_found(
    mock_identification_agent,
    mock_tool_registry,
    tracking_result,
    expected_status,
    expected_message_contains,
):
    """Test that missing tracking information is handled correctly."""
    mock_tool_registry.execute_tool.return_value = tracking_result
    
    result_str = await get_order_tracking(
        session_id=SESSION_ID,
        user_id=USER_ID,
        order_id=ORDER_ID,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    assert result["status"] == expected_status
    assert result["order_id"] == ORDER_ID
    assert expected_message_contains in result["message"].lower()


@pytest.mark.asyncio
async def test_get_tracking_tracking_exception(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that exceptions during tracking retrieval are handled gracefully."""
    mock_tool_registry.execute_tool.side_effect = Exception("MCP server error")
    
    result_str = await get_order_tracking(
        session_id=SESSION_ID,
        user_id=USER_ID,
        order_id=ORDER_ID,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    assert result["status"] == "error"
    assert result["order_id"] == ORDER_ID
    assert "Failed to retrieve tracking information" in result["message"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "shipping_status",
    [
        "pending",
        "in_transit",
        "delivered",
        "cancelled",
    ],
)
async def test_get_tracking_various_shipping_statuses(
    mock_identification_agent,
    mock_tool_registry,
    shipping_status,
):
    """Test that tracking handles various shipping statuses correctly."""
    tracking_data = _create_tracking_data(shipping_status=shipping_status)
    mock_tool_registry.execute_tool.return_value = tracking_data
    
    result_str = await get_order_tracking(
        session_id=SESSION_ID,
        user_id=USER_ID,
        order_id=ORDER_ID,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    assert result["status"] == "success"
    assert result["tracking"]["shipping_status"] == shipping_status


@pytest.mark.asyncio
async def test_get_tracking_includes_all_tracking_fields(
    mock_identification_agent,
    mock_tool_registry,
):
    """Test that tracking result includes all expected fields."""
    order_date = datetime.now() - timedelta(days=2)
    estimated_delivery = datetime.now() + timedelta(days=3)
    
    tracking_data = _create_tracking_data(
        shipping_status="in_transit",
        estimated_delivery_date=estimated_delivery,
        order_date=order_date,
    )
    mock_tool_registry.execute_tool.return_value = tracking_data
    
    result_str = await get_order_tracking(
        session_id=SESSION_ID,
        user_id=USER_ID,
        order_id=ORDER_ID,
        identification_agent=mock_identification_agent,
        tool_registry=mock_tool_registry,
    )
    
    result = json.loads(result_str)
    tracking = result["tracking"]
    
    assert tracking["order_id"] == ORDER_ID
    assert tracking["user_id"] == USER_ID
    assert tracking["shipping_status"] == "in_transit"
    assert "estimated_delivery_date" in tracking
    assert "order_date" in tracking


