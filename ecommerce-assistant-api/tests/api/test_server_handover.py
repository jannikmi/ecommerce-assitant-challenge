"""Unit tests for handover tracking in ChatResponse.

These tests verify that handover information from AgentResponse is correctly
included in ChatResponse returned by the API.
"""

import pytest
from unittest.mock import MagicMock, AsyncMock

from assistant_api.server import _transform_agent_response
from assistant_api.agent_base.core import AgentResponse, Agent
from assistant_api.schemas.orchestrator import OrchestratorResponse
from assistant_api.schemas.api import ChatResponse


# Import fixtures from test_server.py
from tests.api.test_server import client_with_agents, mock_orchestrator_agent


def test_transform_agent_response_includes_handover():
    """Test that _transform_agent_response includes handover in ChatResponse."""
    response_data = OrchestratorResponse(
        intent="order_cancellation",
        message="Order cancelled successfully",
        action_taken="trigger_order_cancellation",
    )
    
    agent_response = AgentResponse(
        response_data=response_data,
        agent_name="OrchestratorAgent",
        tool_calls=[
            {"tool": "trigger_order_cancellation", "input": {}, "result": {}}
        ],
        handover="OrderIdentificationAgent → OrderCancellationAgent",
    )
    
    chat_response = _transform_agent_response(
        agent_response=agent_response,
        agent_name=agent_response.agent_name,
        handover=agent_response.handover,
    )
    
    assert isinstance(chat_response, ChatResponse)
    assert chat_response.handover == "OrderIdentificationAgent → OrderCancellationAgent"
    assert chat_response.agent == "OrchestratorAgent"
    assert chat_response.response == "Order cancelled successfully"


def test_transform_agent_response_without_handover():
    """Test that _transform_agent_response handles None handover."""
    response_data = OrchestratorResponse(
        intent="product_information",
        message="Product information retrieved",
        action_taken="get_product_information",
    )
    
    agent_response = AgentResponse(
        response_data=response_data,
        agent_name="OrchestratorAgent",
        tool_calls=[],
        handover=None,
    )
    
    chat_response = _transform_agent_response(
        agent_response=agent_response,
        agent_name=agent_response.agent_name,
        handover=agent_response.handover,
    )
    
    assert chat_response.handover is None


def test_transform_agent_response_includes_combined_tool_calls():
    """Test that _transform_agent_response includes combined tool calls from handover chain."""
    response_data = OrchestratorResponse(
        intent="order_cancellation",
        message="Order cancelled",
        action_taken="trigger_order_cancellation",
    )
    
    # AgentResponse with nested tool calls
    agent_response = AgentResponse(
        response_data=response_data,
        agent_name="OrchestratorAgent",
        tool_calls=[
            {"tool": "trigger_order_cancellation", "input": {}, "result": {}},
            {"tool": "list_orders", "input": {}, "result": {}},  # From identification agent
            {"tool": "cancel_order", "input": {}, "result": {}},  # From MCP
        ],
        handover="OrderIdentificationAgent",
    )
    
    chat_response = _transform_agent_response(
        agent_response=agent_response,
        agent_name=agent_response.agent_name,
        handover=agent_response.handover,
    )
    
    # Verify all tool calls are included
    assert len(chat_response.tool_calls) == 3
    tool_names = [tc.get("tool") for tc in chat_response.tool_calls]
    assert "trigger_order_cancellation" in tool_names
    assert "list_orders" in tool_names
    assert "cancel_order" in tool_names


# Note: Endpoint tests with handover are covered in test_server.py
# These tests focus on the transformation logic

