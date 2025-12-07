"""Test cases for the FastAPI HTTP server endpoints."""

import pytest
from unittest.mock import AsyncMock
from fastapi.testclient import TestClient

from assistant_api.server import app
from assistant_api.agent_base.core import Agent, AgentResponse
from assistant_api.agent_base.exceptions import AgentBaseError, LLMError
from assistant_api.schemas.order_identification import OrderIdentificationResponse, OrderIdentificationInput
from assistant_api.schemas.orchestrator import OrchestratorResponse, OrchestratorInput


@pytest.fixture
def mock_identification_agent():
    """Create a mock identification agent for testing."""
    agent = AsyncMock(spec=Agent)
    return agent


@pytest.fixture
def mock_orchestrator_agent():
    """Create a mock orchestrator agent for testing."""
    agent = AsyncMock(spec=Agent)
    return agent


@pytest.fixture
def client_with_agents(mock_orchestrator_agent):
    """Create a test client with mocked orchestrator agent in app state."""
    # Set orchestrator agent in app state before creating the client
    app.state.orchestrator_agent = mock_orchestrator_agent
    return TestClient(app)


@pytest.fixture
def client_without_agents():
    """Create a test client without agents (for error testing)."""
    # Remove orchestrator agent from app state if it exists
    if hasattr(app.state, "orchestrator_agent"):
        delattr(app.state, "orchestrator_agent")
    return TestClient(app)


def test_health_endpoint(client_with_agents):
    """Test the health check endpoint."""
    response = client_with_agents.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_chat_endpoint_success(client_with_agents, mock_orchestrator_agent):
    """Test successful chat endpoint request with complete workflow."""
    # Setup mock orchestrator agent response
    mock_orchestrator_response_data = OrchestratorResponse(
        intent="order_cancellation",
        message="Your order ORD-1234 has been cancelled successfully.",
        action_taken="trigger_order_cancellation",
    )
    
    mock_orchestrator_response = AgentResponse(
        response_data=mock_orchestrator_response_data,
        agent_name="OrchestratorAgent",
        tool_calls=[
            {
                "tool": "trigger_order_cancellation",
                "input": {"user_id": "user123", "order_id": "ORD-1234"},
                "result": {"status": "success", "message": "Order cancelled", "order_id": "ORD-1234"},
                "id": "call_1"
            }
        ]
    )
    
    mock_orchestrator_agent.run.return_value = mock_orchestrator_response
    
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
    assert data["agent"] == "OrchestratorAgent"
    assert len(data["tool_calls"]) == 1
    assert data["handover"] is None
    
    # Verify orchestrator agent was called correctly
    mock_orchestrator_agent.run.assert_called_once()
    call_kwargs = mock_orchestrator_agent.run.call_args.kwargs
    assert call_kwargs["session_id"] == "test_session_123"
    assert call_kwargs["task_input"] == "I want to cancel my order ORD-1234"
    assert isinstance(call_kwargs["structured_input"], OrchestratorInput)
    assert call_kwargs["structured_input"].user_id == "user123"


def test_chat_endpoint_with_tool_call_error(client_with_agents, mock_orchestrator_agent):
    """Test chat endpoint when cancellation tool call has an error."""
    # Setup mock orchestrator agent response with tool error
    mock_orchestrator_response_data = OrchestratorResponse(
        intent="order_cancellation",
        message="Failed to cancel the order. Please try again later.",
        action_taken="trigger_order_cancellation",
    )
    
    mock_orchestrator_response = AgentResponse(
        response_data=mock_orchestrator_response_data,
        agent_name="OrchestratorAgent",
        tool_calls=[
            {
                "tool": "trigger_order_cancellation",
                "input": {"user_id": "user123", "order_id": "ORD-1234"},
                "error": "Order not found",
                "id": "call_123"
            }
        ]
    )
    
    mock_orchestrator_agent.run.return_value = mock_orchestrator_response
    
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
    assert data["tool_calls"][0]["tool"] == "trigger_order_cancellation"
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
    """Test chat endpoint when orchestrator agent is not initialized."""
    request_data = {
        "session_id": "test_session_123",
        "message": "Hello"
    }
    response = client_without_agents.post("/chat", json=request_data)
    
    assert response.status_code == 500
    assert "not initialized" in response.json()["detail"]


def test_chat_endpoint_agent_error(client_with_agents, mock_orchestrator_agent):
    """Test chat endpoint when orchestrator agent raises AgentBaseError."""
    mock_orchestrator_agent.run.side_effect = AgentBaseError("Agent execution failed")
    
    request_data = {
        "session_id": "test_session_123",
        "message": "Hello"
    }
    response = client_with_agents.post("/chat", json=request_data)
    
    assert response.status_code == 500
    assert "I encountered an issue processing your request" in response.json()["detail"]


def test_chat_endpoint_llm_error(client_with_agents, mock_orchestrator_agent):
    """Test chat endpoint when orchestrator agent raises LLMError."""
    mock_orchestrator_agent.run.side_effect = LLMError("LLM API error")
    
    request_data = {
        "session_id": "test_session_123",
        "message": "Hello"
    }
    response = client_with_agents.post("/chat", json=request_data)
    
    assert response.status_code == 500
    assert "I'm having trouble processing your request" in response.json()["detail"]


def test_chat_endpoint_unexpected_error(client_with_agents, mock_orchestrator_agent):
    """Test chat endpoint when orchestrator agent raises unexpected exception."""
    mock_orchestrator_agent.run.side_effect = ValueError("Unexpected error")
    
    request_data = {
        "session_id": "test_session_123",
        "message": "Hello"
    }
    response = client_with_agents.post("/chat", json=request_data)
    
    assert response.status_code == 500
    assert "I'm having trouble processing your request right now" in response.json()["detail"]


def test_chat_endpoint_needs_info(client_with_agents, mock_orchestrator_agent):
    """Test chat endpoint when orchestrator agent needs more information."""
    # Setup mock orchestrator agent response asking for order ID
    mock_orchestrator_response_data = OrchestratorResponse(
        intent="order_cancellation",
        message="I'd be happy to help you cancel your order. Could you please provide your order ID?",
        action_taken=None,
    )
    
    mock_orchestrator_response = AgentResponse(
        response_data=mock_orchestrator_response_data,
        agent_name="OrchestratorAgent",
        tool_calls=[]
    )
    
    mock_orchestrator_agent.run.return_value = mock_orchestrator_response
    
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
    assert data["agent"] == "OrchestratorAgent"
    assert len(data["tool_calls"]) == 0
    assert data["handover"] is None


def test_chat_endpoint_multiple_tool_calls(client_with_agents, mock_orchestrator_agent):
    """Test chat endpoint with multiple tool calls from orchestrator agent."""
    # Setup mock orchestrator agent response with tool calls
    mock_orchestrator_response_data = OrchestratorResponse(
        intent="order_cancellation",
        message="Order cancelled successfully.",
        action_taken="trigger_order_cancellation",
    )
    
    mock_orchestrator_response = AgentResponse(
        response_data=mock_orchestrator_response_data,
        agent_name="OrchestratorAgent",
        tool_calls=[
            {
                "tool": "trigger_order_cancellation",
                "input": {"user_id": "user123", "product_name": "headphones"},
                "result": {"status": "success", "message": "Order cancelled", "order_id": "ORD-1234"},
                "id": "call_1"
            }
        ]
    )
    
    mock_orchestrator_agent.run.return_value = mock_orchestrator_response
    
    # Make request
    request_data = {
        "session_id": "test_session_123",
        "message": "Cancel my order for headphones"
    }
    response = client_with_agents.post("/chat", json=request_data)
    
    # Verify response
    assert response.status_code == 200
    data = response.json()
    assert len(data["tool_calls"]) == 1
    assert data["tool_calls"][0]["tool"] == "trigger_order_cancellation"
    assert data["handover"] is None

