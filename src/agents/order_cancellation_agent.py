"""OrderCancellationAgent implementation.

This agent handles order cancellation requests by extracting information from user input,
calling deterministic business logic tools, and communicating results to users.
"""

import sys
from pathlib import Path
from typing import Dict, Any

from src.agent_base.spec import AgentSpec
from src.agent_base.core import Agent
from src.agent_base.tools import ToolRegistry
from src.inference.llm_interface import LLMInterface
from src.schemas.order_cancellation import OrderCancellationResponse
from src.settings.llm import LLMSettings


def get_order_cancellation_agent_spec(llm_settings: LLMSettings) -> AgentSpec:
    """
    Get the AgentSpec for OrderCancellationAgent (useful for testing or inspection).
    
    Args:
        llm_settings: LLM settings to use for model configuration
        
    Returns:
        The AgentSpec instance
    """
    model_config: Dict[str, Any] = {
        "model": llm_settings.openai_model,
        "temperature": llm_settings.openai_temperature,
    }
    
    if llm_settings.reasoning_effort:
        model_config["reasoning_effort"] = llm_settings.reasoning_effort
    
    return AgentSpec(
        name="OrderCancellationAgent",
        description="Handles order cancellation requests by extracting order information and calling business logic tools",
        prompt_template=Path(__file__).parent.parent / "prompts" / "order_cancellation_agent.txt",
        response_model=OrderCancellationResponse,
        tools=[
            "cancel_order",
            "find_order_by_product",
            # Note: MCP resources (get_order_resource, get_user_orders_resource) 
            # are available automatically but not listed in tools list as they're resources, not tools
        ],
        model_config=model_config,
        max_loops=5,
    )


def create_order_cancellation_agent(
    llm: LLMInterface
) -> Agent:
    """
    Factory function to create an OrderCancellationAgent instance.
    
    The agent is configured to:
    - Use the order cancellation prompt template
    - Return OrderCancellationResponse structured output
    - Have access to all MCP tools and resources for order operations via the MCP server in src/business/mcp_server.py
    - Use LLM settings for model configuration
    
    The ToolRegistry is automatically configured to use the business logic MCP server.
    
    Args:
        llm: The LLM interface to use for generating responses
        
    Returns:
        An Agent instance configured for order cancellation
    """
    # Load LLM settings for model configuration
    llm_settings = LLMSettings()
    
    # Get the agent spec using the shared function
    spec = get_order_cancellation_agent_spec(llm_settings)
    
    # Create and configure ToolRegistry to use the business logic MCP server
    tool_registry = ToolRegistry()
    # Register the MCP server from src/business/mcp_server.py
    # The server is run as a Python module via stdio
    tool_registry.register_mcp_server(
        command=sys.executable,
        args=["-m", "src.business.mcp_server"]
    )
    
    return Agent(spec=spec, llm=llm, tool_registry=tool_registry)

