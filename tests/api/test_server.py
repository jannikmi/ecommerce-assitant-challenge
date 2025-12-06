"""Test cases for the FastAPI HTTP server endpoints."""

import pytest
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient

from src.api.server import app
from src.agent_base.core import Agent, AgentResponse
from src.agent_base.exceptions import AgentBaseError, LLMError
from src.schemas.order_cancellation import OrderCancellationResponse


@pytest.fixture
def mock_agent():
    """Create a mock agent for testing."""
    agent = AsyncMock(spec=Agent)
    return agent


@pytest.fixture
def client_with_agent(mock_agent):
    """Create a test client with a mocked agent in app state."""
    # Set the agent in app state before creating the client
    app.state.agent = mock_agent
    return TestClient(app)


@pytest.fixture
def client_without_agent():
    """Create a test client without an agent (for error testing)."""
    # Remove agent from app state if it exists
    if hasattr(app.state, "agent"):
        delattr(app.state, "agent")
    return TestClient(app)


def test_health_endpoint(client_with_agent):
    """Test the health check endpoint."""
    response = client_with_agent.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_chat_endpoint_success(client_with_agent, mock_agent):
    """Test successful chat endpoint request."""
    # Setup mock agent response
    mock_response_data = OrderCancellationResponse(
        status="success",
        message="Your order ORD-1234 has been cancelled successfully.",
        order_id="ORD-1234",
        requires_order_id=False,
        requires_product_name=False,
        cancellation_result={"status": "cancelled", "refunded": True}
    )
    
    mock_agent_response = AgentResponse(
        response_data=mock_response_data,
        agent_name="OrderCancellationAgent",
        tool_calls=[
            {
                "tool": "cancel_order",
                "input": {"orderId": "ORD-1234"},
                "result": {"status": "cancelled", "refunded": True},
                "id": "call_123"
            }
        ]
    )
    
    mock_agent.run.return_value = mock_agent_response
    
    # Make request
    request_data = {
        "session_id": "test_session_123",
        "message": "I want to cancel my order ORD-1234"
    }
    response = client_with_agent.post("/chat", json=request_data)
    
    # Verify response
    assert response.status_code == 200
    data = response.json()
    assert data["response"] == "Your order ORD-1234 has been cancelled successfully."
    assert data["agent"] == "OrderCancellationAgent"
    assert len(data["tool_calls"]) == 1
    assert data["tool_calls"][0]["tool"] == "cancel_order"
    assert data["tool_calls"][0]["input"] == {"orderId": "ORD-1234"}
    assert data["tool_calls"][0]["result"] == {"status": "cancelled", "refunded": True}
    assert data["handover"] is None
    
    # Verify agent was called correctly
    mock_agent.run.assert_called_once_with(
        session_id="test_session_123",
        task_input="I want to cancel my order ORD-1234"
    )


def test_chat_endpoint_with_tool_call_error(client_with_agent, mock_agent):
    """Test chat endpoint when tool call has an error."""
    # Setup mock agent response with tool error
    mock_response_data = OrderCancellationResponse(
        status="error",
        message="Failed to cancel the order. Please try again later.",
        order_id="ORD-1234",
        requires_order_id=False,
        requires_product_name=False,
        cancellation_result=None
    )
    
    mock_agent_response = AgentResponse(
        response_data=mock_response_data,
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
    
    mock_agent.run.return_value = mock_agent_response
    
    # Make request
    request_data = {
        "session_id": "test_session_123",
        "message": "Cancel order ORD-1234"
    }
    response = client_with_agent.post("/chat", json=request_data)
    
    # Verify response
    assert response.status_code == 200
    data = response.json()
    assert data["response"] == "Failed to cancel the order. Please try again later."
    assert len(data["tool_calls"]) == 1
    assert data["tool_calls"][0]["tool"] == "cancel_order"
    assert data["tool_calls"][0]["result"] == {"error": "Order not found"}


def test_chat_endpoint_invalid_request(client_with_agent):
    """Test chat endpoint with invalid request data."""
    # Missing required fields
    response = client_with_agent.post("/chat", json={})
    assert response.status_code == 422
    
    # Missing message
    response = client_with_agent.post("/chat", json={"session_id": "test"})
    assert response.status_code == 422
    
    # Missing session_id
    response = client_with_agent.post("/chat", json={"message": "test"})
    assert response.status_code == 422


def test_chat_endpoint_agent_not_initialized(client_without_agent):
    """Test chat endpoint when agent is not initialized."""
    request_data = {
        "session_id": "test_session_123",
        "message": "Hello"
    }
    response = client_without_agent.post("/chat", json=request_data)
    
    assert response.status_code == 500
    assert "Agent not initialized" in response.json()["detail"]


def test_chat_endpoint_agent_error(client_with_agent, mock_agent):
    """Test chat endpoint when agent raises AgentBaseError."""
    mock_agent.run.side_effect = AgentBaseError("Agent execution failed")
    
    request_data = {
        "session_id": "test_session_123",
        "message": "Hello"
    }
    response = client_with_agent.post("/chat", json=request_data)
    
    assert response.status_code == 500
    assert "Agent execution failed" in response.json()["detail"]


def test_chat_endpoint_llm_error(client_with_agent, mock_agent):
    """Test chat endpoint when agent raises LLMError."""
    mock_agent.run.side_effect = LLMError("LLM API error")
    
    request_data = {
        "session_id": "test_session_123",
        "message": "Hello"
    }
    response = client_with_agent.post("/chat", json=request_data)
    
    assert response.status_code == 500
    assert "LLM error" in response.json()["detail"]


def test_chat_endpoint_unexpected_error(client_with_agent, mock_agent):
    """Test chat endpoint when agent raises unexpected exception."""
    mock_agent.run.side_effect = ValueError("Unexpected error")
    
    request_data = {
        "session_id": "test_session_123",
        "message": "Hello"
    }
    response = client_with_agent.post("/chat", json=request_data)
    
    assert response.status_code == 500
    assert "Internal server error" in response.json()["detail"]


def test_chat_endpoint_needs_info(client_with_agent, mock_agent):
    """Test chat endpoint when agent needs more information."""
    # Setup mock agent response asking for order ID
    mock_response_data = OrderCancellationResponse(
        status="needs_info",
        message="I'd be happy to help you cancel your order. Could you please provide your order ID?",
        order_id=None,
        requires_order_id=True,
        requires_product_name=False,
        cancellation_result=None
    )
    
    mock_agent_response = AgentResponse(
        response_data=mock_response_data,
        agent_name="OrderCancellationAgent",
        tool_calls=[]
    )
    
    mock_agent.run.return_value = mock_agent_response
    
    # Make request
    request_data = {
        "session_id": "test_session_123",
        "message": "I want to cancel my order"
    }
    response = client_with_agent.post("/chat", json=request_data)
    
    # Verify response
    assert response.status_code == 200
    data = response.json()
    assert data["response"] == "I'd be happy to help you cancel your order. Could you please provide your order ID?"
    assert data["agent"] == "OrderCancellationAgent"
    assert len(data["tool_calls"]) == 0


def test_chat_endpoint_multiple_tool_calls(client_with_agent, mock_agent):
    """Test chat endpoint with multiple tool calls."""
    # Setup mock agent response with multiple tool calls
    mock_response_data = OrderCancellationResponse(
        status="success",
        message="Order cancelled successfully.",
        order_id="ORD-1234",
        requires_order_id=False,
        requires_product_name=False,
        cancellation_result={"status": "cancelled", "refunded": True}
    )
    
    mock_agent_response = AgentResponse(
        response_data=mock_response_data,
        agent_name="OrderCancellationAgent",
        tool_calls=[
            {
                "tool": "find_order_by_product",
                "input": {"productName": "headphones"},
                "result": {"orderId": "ORD-1234"},
                "id": "call_1"
            },
            {
                "tool": "cancel_order",
                "input": {"orderId": "ORD-1234"},
                "result": {"status": "cancelled", "refunded": True},
                "id": "call_2"
            }
        ]
    )
    
    mock_agent.run.return_value = mock_agent_response
    
    # Make request
    request_data = {
        "session_id": "test_session_123",
        "message": "Cancel my order for headphones"
    }
    response = client_with_agent.post("/chat", json=request_data)
    
    # Verify response
    assert response.status_code == 200
    data = response.json()
    assert len(data["tool_calls"]) == 2
    assert data["tool_calls"][0]["tool"] == "find_order_by_product"
    assert data["tool_calls"][1]["tool"] == "cancel_order"

