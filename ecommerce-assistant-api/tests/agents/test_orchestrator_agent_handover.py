"""Unit tests for handover tracking in OrchestratorAgent.

These tests verify that OrchestratorAgent correctly extracts and tracks handovers
from tool results and includes them in AgentResponse.
"""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock

from assistant_api.agents.orchestrator_agent import OrchestratorAgent
from assistant_api.agent_base.core import AgentResponse
from assistant_api.agent_base.spec import AgentSpec
from assistant_api.inference.llm_interface import LLMResponse
from assistant_api.schemas.orchestrator import OrchestratorResponse


@pytest.fixture
def mock_llm():
    """Create a mock LLM interface."""
    llm = MagicMock()
    llm.generate_response = AsyncMock()
    return llm


@pytest.fixture
def mock_tool_registry():
    """Create a mock ToolRegistry."""
    registry = MagicMock()
    registry.execute_tool = AsyncMock()
    registry.get_all_tools = MagicMock(return_value=[])
    registry.start = AsyncMock()
    registry.stop = AsyncMock()
    return registry


@pytest.fixture
def mock_state_store():
    """Create a mock state store."""
    from assistant_api.state.memory import InMemoryStateStore
    return InMemoryStateStore()


@pytest.fixture
def orchestrator_agent_spec():
    """Create a minimal AgentSpec for OrchestratorAgent."""
    from pathlib import Path
    # Use a dummy path for prompt template (won't be used in these tests)
    dummy_prompt = Path(__file__).parent.parent / "src" / "assistant_api" / "prompts" / "orchestrator_agent.txt"
    return AgentSpec(
        name="OrchestratorAgent",
        description="Test orchestrator",
        prompt_template=dummy_prompt,
        response_model=OrchestratorResponse,
        input_model=None,
        tools=[],
        model_config={},
        max_loops=5,
    )


@pytest.fixture
def orchestrator_agent(mock_llm, mock_tool_registry, mock_state_store, orchestrator_agent_spec):
    """Create an OrchestratorAgent instance for testing."""
    agent = OrchestratorAgent(
        spec=orchestrator_agent_spec,
        llm=mock_llm,
        tool_registry=mock_tool_registry,
    )
    # Set state_store directly since Agent doesn't take it in __init__
    agent.state_store = mock_state_store
    return agent


def test_orchestrator_agent_extracts_handover_from_tool_result(orchestrator_agent):
    """Test that OrchestratorAgent extracts handover from tool result."""
    session_id = "test_session_123"
    
    # Create a tool result with handover information
    tool_result = {
        "status": "success",
        "message": "Order cancelled",
        "_handover": "OrderIdentificationAgent",
        "_nested_tool_calls": [
            {"tool": "list_orders", "input": {}, "result": {}}
        ],
    }
    result_str = json.dumps(tool_result)
    
    # Execute tool (simulating what happens in _execute_single_tool)
    log_entry = {"tool": "trigger_order_cancellation", "input": {}}
    
    # Mock tool_registry.execute_tool to return our result
    orchestrator_agent.tool_registry.execute_tool = AsyncMock(return_value=result_str)
    
    # Call _execute_single_tool
    import asyncio
    final_result = asyncio.run(
        orchestrator_agent._execute_single_tool(
            session_id=session_id,
            name="trigger_order_cancellation",
            args={},
            log_entry=log_entry,
        )
    )
    
    # Verify handover was extracted and stored
    assert session_id in orchestrator_agent._session_handovers
    handover_chain, nested_tool_calls = orchestrator_agent._session_handovers[session_id]
    assert "OrderIdentificationAgent" in handover_chain
    assert len(nested_tool_calls) == 1
    
    # Verify _handover and _nested_tool_calls were removed from result
    final_result_data = json.loads(final_result)
    assert "_handover" not in final_result_data
    assert "_nested_tool_calls" not in final_result_data


def test_orchestrator_agent_extracts_handover_chain(orchestrator_agent):
    """Test that OrchestratorAgent extracts handover chain correctly."""
    session_id = "test_session_123"
    
    tool_result = {
        "status": "success",
        "_handover": "OrderIdentificationAgent → OrderCancellationAgent",
        "_nested_tool_calls": [],
    }
    result_str = json.dumps(tool_result)
    
    orchestrator_agent.tool_registry.execute_tool = AsyncMock(return_value=result_str)
    
    log_entry = {"tool": "trigger_order_cancellation", "input": {}}
    import asyncio
    asyncio.run(
        orchestrator_agent._execute_single_tool(
            session_id=session_id,
            name="trigger_order_cancellation",
            args={},
            log_entry=log_entry,
        )
    )
    
    # Verify handover chain was parsed correctly
    assert session_id in orchestrator_agent._session_handovers
    handover_chain, _ = orchestrator_agent._session_handovers[session_id]
    assert "OrderIdentificationAgent" in handover_chain
    assert "OrderCancellationAgent" in handover_chain


def test_orchestrator_agent_handles_final_response_with_handover(orchestrator_agent):
    """Test that OrchestratorAgent includes handover in final AgentResponse."""
    session_id = "test_session_123"
    
    # Set up handover tracking
    orchestrator_agent._session_handovers[session_id] = (
        ["OrderIdentificationAgent", "OrderCancellationAgent"],
        [{"tool": "list_orders", "input": {}, "result": {}}],
    )
    
    # Create mock LLM response
    response_data = OrchestratorResponse(
        intent="order_cancellation",
        message="Order cancelled successfully",
        action_taken="trigger_order_cancellation",
    )
    mock_response = LLMResponse(content=None)
    mock_response.parsed = response_data
    
    tool_calls_log = [
        {"tool": "trigger_order_cancellation", "input": {}, "result": {}}
    ]
    
    # Call _handle_final_response
    agent_response = orchestrator_agent._handle_final_response(
        session_id=session_id,
        response=mock_response,
        tool_calls_log=tool_calls_log,
    )
    
    # Verify handover chain is included
    assert agent_response.handover == "OrderIdentificationAgent → OrderCancellationAgent"
    
    # Verify nested tool calls are combined
    assert len(agent_response.tool_calls) == 2  # orchestrator tool + nested tool
    tool_names = [tc.get("tool") for tc in agent_response.tool_calls]
    assert "trigger_order_cancellation" in tool_names
    assert "list_orders" in tool_names
    
    # Verify session tracking was cleaned up
    assert session_id not in orchestrator_agent._session_handovers


def test_orchestrator_agent_removes_duplicate_handovers(orchestrator_agent):
    """Test that OrchestratorAgent removes duplicate agents from handover chain."""
    session_id = "test_session_123"
    
    # Set up handover tracking with duplicates
    orchestrator_agent._session_handovers[session_id] = (
        ["OrderIdentificationAgent", "OrderCancellationAgent", "OrderIdentificationAgent"],
        [],
    )
    
    response_data = OrchestratorResponse(
        intent="order_cancellation",
        message="Done",
        action_taken="trigger_order_cancellation",
    )
    mock_response = LLMResponse(content=None)
    mock_response.parsed = response_data
    
    agent_response = orchestrator_agent._handle_final_response(
        session_id=session_id,
        response=mock_response,
        tool_calls_log=[],
    )
    
    # Verify duplicates are removed
    assert agent_response.handover == "OrderIdentificationAgent → OrderCancellationAgent"
    # Should only appear once
    assert agent_response.handover.count("OrderIdentificationAgent") == 1


def test_orchestrator_agent_handles_no_handover(orchestrator_agent):
    """Test that OrchestratorAgent handles case with no handover."""
    session_id = "test_session_123"
    
    response_data = OrchestratorResponse(
        intent="product_information",
        message="Product info retrieved",
        action_taken="get_product_information",
    )
    mock_response = LLMResponse(content=None)
    mock_response.parsed = response_data
    
    tool_calls_log = [
        {"tool": "get_product_information", "input": {}, "result": {}}
    ]
    
    agent_response = orchestrator_agent._handle_final_response(
        session_id=session_id,
        response=mock_response,
        tool_calls_log=tool_calls_log,
    )
    
    # Verify no handover when none was tracked
    assert agent_response.handover is None
    assert len(agent_response.tool_calls) == 1


def test_orchestrator_agent_handles_non_json_tool_result(orchestrator_agent):
    """Test that OrchestratorAgent handles non-JSON tool results gracefully."""
    session_id = "test_session_123"
    
    # Non-JSON result (plain string)
    result_str = "Simple string result"
    
    orchestrator_agent.tool_registry.execute_tool = AsyncMock(return_value=result_str)
    
    log_entry = {"tool": "get_product_information", "input": {}}
    import asyncio
    final_result = asyncio.run(
        orchestrator_agent._execute_single_tool(
            session_id=session_id,
            name="get_product_information",
            args={},
            log_entry=log_entry,
        )
    )
    
    # Should return the string as-is without error
    assert final_result == result_str
    # Should not have stored any handover info
    assert session_id not in orchestrator_agent._session_handovers

