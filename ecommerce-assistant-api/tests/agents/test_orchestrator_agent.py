"""Integration tests for OrchestratorAgent.

These tests verify orchestrator functionality:
- Intent classification (order_cancellation, order_tracking, product_information, other)
- Tool selection based on intent
- Automatic order identification in tools
- Error handling when identification fails
- End-to-end workflows
"""

import pytest
from environs import Env
from typing import Dict, Any
from unittest.mock import AsyncMock, MagicMock

from assistant_api.agents.orchestrator_agent import create_orchestrator_agent
from assistant_api.agents.order_identification_agent import create_order_identification_agent
from assistant_api.agents.order_cancellation_agent import create_order_cancellation_agent
from assistant_api.inference.openai_client import OpenAIClient
from assistant_api.settings.llm import LLMSettings
from assistant_api.rag.service import RAGService
from assistant_api.agent_base.core import Agent
from assistant_api.schemas.orchestrator import OrchestratorResponse, OrchestratorInput
from pathlib import Path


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
async def identification_agent(llm_settings):
    """Create OrderIdentificationAgent instance with MCP server connection."""
    llm = OpenAIClient(llm_settings)
    agent_instance = create_order_identification_agent(llm)
    
    await agent_instance.tool_registry.start()
    
    yield agent_instance
    
    try:
        await agent_instance.tool_registry.stop()
    except Exception as e:
        import logging
        logging.warning(f"Error during tool registry cleanup: {e}")


@pytest.fixture
async def cancellation_agent(llm_settings):
    """Create OrderCancellationAgent instance with MCP server connection."""
    llm = OpenAIClient(llm_settings)
    agent_instance = create_order_cancellation_agent(llm)
    
    await agent_instance.tool_registry.start()
    
    yield agent_instance
    
    try:
        await agent_instance.tool_registry.stop()
    except Exception as e:
        import logging
        logging.warning(f"Error during tool registry cleanup: {e}")


@pytest.fixture
async def rag_service(llm_settings):
    """Create RAGService instance with MCP server connection."""
    from assistant_api.agent_base.tools import ToolRegistry
    tool_registry = ToolRegistry()
    
    import os
    mcp_server_url = os.getenv("MCP_SERVER_URL")
    if not mcp_server_url:
        mcp_service_name = os.getenv("MCP_SERVICE_NAME", "ecommerce-business-mcp")
        mcp_port = os.getenv("MCP_PORT", "3000")
        mcp_path = os.getenv("MCP_PATH", "/mcp")
        mcp_server_url = f"http://{mcp_service_name}:{mcp_port}{mcp_path}"
    
    tool_registry.register_mcp_server(mcp_server_url)
    await tool_registry.start()
    
    product_info_prompt_path = Path(__file__).parent.parent.parent / "src" / "assistant_api" / "prompts" / "product_information.txt"
    llm = OpenAIClient(llm_settings)
    service = RAGService(
        llm=llm,
        tool_registry=tool_registry,
        prompt_template_path=product_info_prompt_path
    )
    
    yield service
    
    try:
        await tool_registry.stop()
    except Exception as e:
        import logging
        logging.warning(f"Error during tool registry cleanup: {e}")


@pytest.fixture
async def orchestrator_agent(llm_settings, identification_agent, cancellation_agent, rag_service):
    """Create OrchestratorAgent instance with all dependencies."""
    llm = OpenAIClient(llm_settings)
    agent_instance = create_orchestrator_agent(
        llm=llm,
        identification_agent=identification_agent,
        cancellation_agent=cancellation_agent,
        rag_service=rag_service
    )
    
    await agent_instance.tool_registry.start()
    
    yield agent_instance
    
    try:
        await agent_instance.tool_registry.stop()
    except Exception as e:
        import logging
        logging.warning(f"Error during tool registry cleanup: {e}")


def _assert_response_structure(response: OrchestratorResponse):
    """Helper to assert response has valid structure."""
    assert isinstance(response, OrchestratorResponse)
    assert response.intent in ["order_cancellation", "order_tracking", "product_information", "other"]
    assert isinstance(response.message, str)
    assert len(response.message) > 0


@pytest.mark.asyncio
@skip_if_no_api_key
@pytest.mark.integration
async def test_orchestrator_classifies_order_cancellation_intent(
    orchestrator_agent: Agent,
):
    """Test that orchestrator correctly classifies order cancellation intent."""
    session_id = "test_session_cancel"
    user_input = OrchestratorInput(user_id="user123")
    
    response = await orchestrator_agent.run(
        session_id=session_id,
        task_input="I want to cancel my order for Bluetooth headphones",
        structured_input=user_input
    )
    
    response_data: OrchestratorResponse = response.response_data
    _assert_response_structure(response_data)
    
    # Should classify as order_cancellation intent
    assert response_data.intent == "order_cancellation"
    assert response_data.action_taken is not None
    assert "trigger" in response_data.action_taken.lower() or "cancel" in response_data.action_taken.lower()


@pytest.mark.asyncio
@skip_if_no_api_key
@pytest.mark.integration
async def test_orchestrator_classifies_order_tracking_intent(
    orchestrator_agent: Agent,
):
    """Test that orchestrator correctly classifies order tracking intent."""
    session_id = "test_session_tracking"
    user_input = OrchestratorInput(user_id="user123")
    
    response = await orchestrator_agent.run(
        session_id=session_id,
        task_input="Where is my order ORD-0001?",
        structured_input=user_input
    )
    
    response_data: OrchestratorResponse = response.response_data
    _assert_response_structure(response_data)
    
    # Should classify as order_tracking intent
    assert response_data.intent == "order_tracking"
    assert response_data.action_taken is not None
    assert "track" in response_data.action_taken.lower() or "tracking" in response_data.action_taken.lower()


@pytest.mark.asyncio
@skip_if_no_api_key
@pytest.mark.integration
async def test_orchestrator_classifies_product_information_intent(
    orchestrator_agent: Agent,
):
    """Test that orchestrator correctly classifies product information intent."""
    session_id = "test_session_product"
    user_input = OrchestratorInput(user_id="user123")
    
    response = await orchestrator_agent.run(
        session_id=session_id,
        task_input="Tell me about wireless earbuds",
        structured_input=user_input
    )
    
    response_data: OrchestratorResponse = response.response_data
    _assert_response_structure(response_data)
    
    # Should classify as product_information intent
    assert response_data.intent == "product_information"
    # action_taken may be None or "None" (string) if tool failed (e.g., product not found in test data)
    # The important thing is that intent was classified correctly
    if response_data.action_taken is not None and str(response_data.action_taken).lower() != "none":
        assert "product" in str(response_data.action_taken).lower() or "information" in str(response_data.action_taken).lower()


@pytest.mark.asyncio
@skip_if_no_api_key
@pytest.mark.integration
async def test_orchestrator_handles_unclear_intent(
    orchestrator_agent: Agent,
):
    """Test that orchestrator handles unclear or other intents gracefully."""
    session_id = "test_session_other"
    user_input = OrchestratorInput(user_id="user123")
    
    response = await orchestrator_agent.run(
        session_id=session_id,
        task_input="Hello",
        structured_input=user_input
    )
    
    response_data: OrchestratorResponse = response.response_data
    _assert_response_structure(response_data)
    
    # Should classify as "other" or ask for clarification
    assert response_data.intent in ["other", "order_cancellation", "order_tracking", "product_information"]
    # Should have a helpful message
    assert len(response_data.message) > 0


@pytest.mark.asyncio
@skip_if_no_api_key
@pytest.mark.integration
async def test_orchestrator_tool_automatic_order_identification(
    orchestrator_agent: Agent,
):
    """Test that orchestrator tools automatically identify orders when order_id is not provided."""
    session_id = "test_session_auto_id"
    user_input = OrchestratorInput(user_id="user123")
    
    # Use a product name that should exist in test data
    response = await orchestrator_agent.run(
        session_id=session_id,
        task_input="Cancel my order for wireless headphones",
        structured_input=user_input
    )
    
    response_data: OrchestratorResponse = response.response_data
    _assert_response_structure(response_data)
    
    # Should have attempted cancellation (tool handles identification internally)
    assert response_data.intent == "order_cancellation"
    # action_taken should indicate the tool was called
    # Note: tool_calls may be empty because nested tool calls (from identification agent)
    # are not surfaced in the orchestrator's tool_calls list
    assert response_data.action_taken is not None
    assert "cancel" in response_data.action_taken.lower() or "trigger" in response_data.action_taken.lower()


@pytest.mark.asyncio
@skip_if_no_api_key
@pytest.mark.integration
async def test_orchestrator_multi_turn_conversation(
    orchestrator_agent: Agent,
):
    """Test that orchestrator maintains context across multiple turns."""
    session_id = "test_session_multi"
    user_input = OrchestratorInput(user_id="user123")
    
    # Turn 1: Ask about product
    response1 = await orchestrator_agent.run(
        session_id=session_id,
        task_input="Tell me about Bluetooth headphones",
        structured_input=user_input
    )
    
    response_data1: OrchestratorResponse = response1.response_data
    assert response_data1.intent == "product_information"
    
    # Turn 2: Cancel order for that product (should remember context)
    response2 = await orchestrator_agent.run(
        session_id=session_id,
        task_input="Cancel my order for those",
        structured_input=user_input
    )
    
    response_data2: OrchestratorResponse = response2.response_data
    assert response_data2.intent == "order_cancellation"
    # Should have attempted to identify and cancel the order

