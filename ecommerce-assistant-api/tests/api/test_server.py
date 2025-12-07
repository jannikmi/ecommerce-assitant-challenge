"""Test cases for the FastAPI HTTP server endpoints."""

import pytest
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient

from assistant_api.server import app
from assistant_api.agent_base.core import Agent, AgentResponse
from assistant_api.agent_base.exceptions import AgentBaseError, LLMError
from assistant_api.schemas.order_cancellation import OrderCancellationResponse, OrderCancellationInput
from assistant_api.schemas.order_identification import OrderIdentificationResponse, OrderIdentificationInput


@pytest.fixture
def mock_identification_agent():
    """Create a mock identification agent for testing."""
    agent = AsyncMock(spec=Agent)
    return agent


@pytest.fixture
def mock_cancellation_agent():
    """Create a mock cancellation agent for testing."""
    agent = AsyncMock(spec=Agent)
    return agent


@pytest.fixture
def client_with_agents(mock_identification_agent, mock_cancellation_agent):
    """Create a test client with mocked agents in app state."""
    # Set both agents in app state before creating the client
    app.state.identification_agent = mock_identification_agent
    app.state.cancellation_agent = mock_cancellation_agent
    return TestClient(app)


@pytest.fixture
def client_without_agents():
    """Create a test client without agents (for error testing)."""
    # Remove agents from app state if they exist
    if hasattr(app.state, "identification_agent"):
        delattr(app.state, "identification_agent")
    if hasattr(app.state, "cancellation_agent"):
        delattr(app.state, "cancellation_agent")
    return TestClient(app)


def test_health_endpoint(client_with_agents):
    """Test the health check endpoint."""
    response = client_with_agents.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_chat_endpoint_success(client_with_agents, mock_identification_agent, mock_cancellation_agent):
    """Test successful chat endpoint request with complete workflow."""
    # Setup mock identification agent response
    mock_identification_response_data = OrderIdentificationResponse(
        status="success",
        message="Order ORD-1234 identified.",
        order_id="ORD-1234",
        requires_order_id=False,
        requires_product_name=False
    )
    
    mock_identification_response = AgentResponse(
        response_data=mock_identification_response_data,
        agent_name="OrderIdentificationAgent",
        tool_calls=[
            {
                "tool": "find_order_by_product",
                "input": {"productName": "headphones"},
                "result": {"orderId": "ORD-1234"},
                "id": "call_1"
            }
        ]
    )
    
    # Setup mock cancellation agent response
    mock_cancellation_response_data = OrderCancellationResponse(
        status="success",
        message="Your order ORD-1234 has been cancelled successfully.",
        order_id="ORD-1234",
        cancellation_result={"status": "cancelled", "refunded": True}
    )
    
    mock_cancellation_response = AgentResponse(
        response_data=mock_cancellation_response_data,
        agent_name="OrderCancellationAgent",
        tool_calls=[
            {
                "tool": "cancel_order",
                "input": {"orderId": "ORD-1234"},
                "result": {"status": "cancelled", "refunded": True},
                "id": "call_2"
            }
        ]
    )
    
    mock_identification_agent.run.return_value = mock_identification_response
    mock_cancellation_agent.run.return_value = mock_cancellation_response
    
    # Make request
    request_data = {
        "session_id": "test_session_123",
        "message": "I want to cancel my order ORD-1234"
    }
    response = client_with_agents.post("/chat", json=request_data)
    
    # Verify response
    assert response.status_code == 200
    data = response.json()
    assert data["response"] == "Your order ORD-1234 has been cancelled successfully."
    assert data["agent"] == "OrderCancellationAgent"
    assert len(data["tool_calls"]) == 2  # Both agents' tool calls combined
    assert data["handover"] == "OrderIdentificationAgent → OrderCancellationAgent"
    
    # Verify agents were called correctly
    mock_identification_agent.run.assert_called_once()
    call_kwargs = mock_identification_agent.run.call_args.kwargs
    assert call_kwargs["session_id"] == "test_session_123"
    assert call_kwargs["task_input"] == "I want to cancel my order ORD-1234"
    assert isinstance(call_kwargs["structured_input"], OrderIdentificationInput)
    assert call_kwargs["structured_input"].user_id == "user123"
    
    mock_cancellation_agent.run.assert_called_once()
    call_kwargs = mock_cancellation_agent.run.call_args.kwargs
    assert call_kwargs["session_id"] == "test_session_123"
    assert call_kwargs["task_input"] == "I want to cancel my order ORD-1234"
    assert isinstance(call_kwargs["structured_input"], OrderCancellationInput)
    assert call_kwargs["structured_input"].order_id == "ORD-1234"


def test_chat_endpoint_with_tool_call_error(client_with_agents, mock_identification_agent, mock_cancellation_agent):
    """Test chat endpoint when cancellation tool call has an error."""
    # Setup mock identification agent response (succeeds)
    mock_identification_response_data = OrderIdentificationResponse(
        status="success",
        message="Order ORD-1234 identified.",
        order_id="ORD-1234",
        requires_order_id=False,
        requires_product_name=False
    )
    
    mock_identification_response = AgentResponse(
        response_data=mock_identification_response_data,
        agent_name="OrderIdentificationAgent",
        tool_calls=[]
    )
    
    # Setup mock cancellation agent response with tool error
    mock_cancellation_response_data = OrderCancellationResponse(
        status="error",
        message="Failed to cancel the order. Please try again later.",
        order_id="ORD-1234",
        cancellation_result=None
    )
    
    mock_cancellation_response = AgentResponse(
        response_data=mock_cancellation_response_data,
        agent_name="OrderCancellationAgent",
        tool_calls=[
            {
                "tool": "cancel_order",
                "input": {"orderId": "ORD-1234"},
                "error": "Order not found",
                "id": "call_123"
            }
        ]
    )
    
    mock_identification_agent.run.return_value = mock_identification_response
    mock_cancellation_agent.run.return_value = mock_cancellation_response
    
    # Make request
    request_data = {
        "session_id": "test_session_123",
        "message": "Cancel order ORD-1234"
    }
    response = client_with_agents.post("/chat", json=request_data)
    
    # Verify response
    assert response.status_code == 200
    data = response.json()
    assert data["response"] == "Failed to cancel the order. Please try again later."
    assert len(data["tool_calls"]) == 1
    assert data["tool_calls"][0]["tool"] == "cancel_order"
    assert data["tool_calls"][0]["result"] == {"error": "Order not found"}


def test_chat_endpoint_invalid_request(client_with_agents):
    """Test chat endpoint with invalid request data."""
    # Missing required fields
    response = client_with_agents.post("/chat", json={})
    assert response.status_code == 422
    
    # Missing message
    response = client_with_agents.post("/chat", json={"session_id": "test"})
    assert response.status_code == 422
    
    # Missing session_id
    response = client_with_agents.post("/chat", json={"message": "test"})
    assert response.status_code == 422


def test_chat_endpoint_agent_not_initialized(client_without_agents):
    """Test chat endpoint when agents are not initialized."""
    request_data = {
        "session_id": "test_session_123",
        "message": "Hello"
    }
    response = client_without_agents.post("/chat", json=request_data)
    
    assert response.status_code == 500
    assert "Agents not initialized" in response.json()["detail"]


def test_chat_endpoint_agent_error(client_with_agents, mock_identification_agent, mock_cancellation_agent):
    """Test chat endpoint when identification agent raises AgentBaseError."""
    mock_identification_agent.run.side_effect = AgentBaseError("Agent execution failed")
    
    request_data = {
        "session_id": "test_session_123",
        "message": "Hello"
    }
    response = client_with_agents.post("/chat", json=request_data)
    
    assert response.status_code == 500
    assert "Agent execution failed" in response.json()["detail"]


def test_chat_endpoint_llm_error(client_with_agents, mock_identification_agent, mock_cancellation_agent):
    """Test chat endpoint when identification agent raises LLMError."""
    mock_identification_agent.run.side_effect = LLMError("LLM API error")
    
    request_data = {
        "session_id": "test_session_123",
        "message": "Hello"
    }
    response = client_with_agents.post("/chat", json=request_data)
    
    assert response.status_code == 500
    assert "LLM error" in response.json()["detail"]


def test_chat_endpoint_unexpected_error(client_with_agents, mock_identification_agent, mock_cancellation_agent):
    """Test chat endpoint when identification agent raises unexpected exception."""
    mock_identification_agent.run.side_effect = ValueError("Unexpected error")
    
    request_data = {
        "session_id": "test_session_123",
        "message": "Hello"
    }
    response = client_with_agents.post("/chat", json=request_data)
    
    assert response.status_code == 500
    assert "Internal server error" in response.json()["detail"]


def test_chat_endpoint_needs_info(client_with_agents, mock_identification_agent, mock_cancellation_agent):
    """Test chat endpoint when identification agent needs more information."""
    # Setup mock identification agent response asking for order ID
    mock_identification_response_data = OrderIdentificationResponse(
        status="needs_info",
        message="I'd be happy to help you cancel your order. Could you please provide your order ID?",
        order_id=None,
        requires_order_id=True,
        requires_product_name=False
    )
    
    mock_identification_response = AgentResponse(
        response_data=mock_identification_response_data,
        agent_name="OrderIdentificationAgent",
        tool_calls=[]
    )
    
    mock_identification_agent.run.return_value = mock_identification_response
    
    # Make request
    request_data = {
        "session_id": "test_session_123",
        "message": "I want to cancel my order"
    }
    response = client_with_agents.post("/chat", json=request_data)
    
    # Verify response
    assert response.status_code == 200
    data = response.json()
    assert data["response"] == "I'd be happy to help you cancel your order. Could you please provide your order ID?"
    assert data["agent"] == "OrderIdentificationAgent"
    assert len(data["tool_calls"]) == 0
    assert data["handover"] is None  # No handover when identification needs info


def test_chat_endpoint_multiple_tool_calls(client_with_agents, mock_identification_agent, mock_cancellation_agent):
    """Test chat endpoint with multiple tool calls from both agents."""
    # Setup mock identification agent response with tool call
    mock_identification_response_data = OrderIdentificationResponse(
        status="success",
        message="Order ORD-1234 identified.",
        order_id="ORD-1234",
        requires_order_id=False,
        requires_product_name=False
    )
    
    mock_identification_response = AgentResponse(
        response_data=mock_identification_response_data,
        agent_name="OrderIdentificationAgent",
        tool_calls=[
            {
                "tool": "find_order_by_product",
                "input": {"productName": "headphones"},
                "result": {"orderId": "ORD-1234"},
                "id": "call_1"
            }
        ]
    )
    
    # Setup mock cancellation agent response with tool call
    mock_cancellation_response_data = OrderCancellationResponse(
        status="success",
        message="Order cancelled successfully.",
        order_id="ORD-1234",
        cancellation_result={"status": "cancelled", "refunded": True}
    )
    
    mock_cancellation_response = AgentResponse(
        response_data=mock_cancellation_response_data,
        agent_name="OrderCancellationAgent",
        tool_calls=[
            {
                "tool": "cancel_order",
                "input": {"orderId": "ORD-1234"},
                "result": {"status": "cancelled", "refunded": True},
                "id": "call_2"
            }
        ]
    )
    
    mock_identification_agent.run.return_value = mock_identification_response
    mock_cancellation_agent.run.return_value = mock_cancellation_response
    
    # Make request
    request_data = {
        "session_id": "test_session_123",
        "message": "Cancel my order for headphones"
    }
    response = client_with_agents.post("/chat", json=request_data)
    
    # Verify response
    assert response.status_code == 200
    data = response.json()
    assert len(data["tool_calls"]) == 2  # Combined from both agents
    assert data["tool_calls"][0]["tool"] == "find_order_by_product"
    assert data["tool_calls"][1]["tool"] == "cancel_order"
    assert data["handover"] == "OrderIdentificationAgent → OrderCancellationAgent"

