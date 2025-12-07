"""OrderIdentificationAgent implementation.

This agent handles order identification requests by extracting order information from user input
(order IDs or product names), using tools to find orders, and returning the identified order_id.
"""

import os
import logging
from pathlib import Path
from typing import Dict, Any

logger = logging.getLogger(__name__)

from assistant_api.agent_base.spec import AgentSpec
from assistant_api.agent_base.core import Agent
from assistant_api.agent_base.tools import ToolRegistry
from assistant_api.inference.llm_interface import LLMInterface
from assistant_api.schemas.order_identification import OrderIdentificationResponse, OrderIdentificationInput
from assistant_api.settings.llm import LLMSettings


def get_order_identification_agent_spec(llm_settings: LLMSettings) -> AgentSpec:
    """
    Get the AgentSpec for OrderIdentificationAgent (useful for testing or inspection).
    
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
        name="OrderIdentificationAgent",
        description="Handles order identification requests by extracting order information (order IDs or product names) and using tools to find orders",
        prompt_template=Path(__file__).parent.parent / "prompts" / "order_identification_agent.txt",
        response_model=OrderIdentificationResponse,
        input_model=OrderIdentificationInput,
        tools=[
            "find_order_by_product",
            # Note: MCP resources (get_order_resource, get_user_orders_resource) 
            # are available automatically but not listed in tools list as they're resources, not tools
        ],
        model_config=model_config,
        max_loops=5,
    )


def create_order_identification_agent(
    llm: LLMInterface
) -> Agent:
    """
    Factory function to create an OrderIdentificationAgent instance.
    
    The agent is configured to:
    - Use the order identification prompt template
    - Return OrderIdentificationResponse structured output
    - Have access to find_order_by_product tool and MCP resources for order lookups via the MCP server
    - Use LLM settings for model configuration
    
    The ToolRegistry is automatically configured to use the business logic MCP server.
    
    Args:
        llm: The LLM interface to use for generating responses
        
    Returns:
        An Agent instance configured for order identification
    """
    # Load LLM settings for model configuration
    llm_settings = LLMSettings()
    
    # Get the agent spec using the shared function
    spec = get_order_identification_agent_spec(llm_settings)
    
    # Create and configure ToolRegistry to use the business logic MCP server
    tool_registry = ToolRegistry()
    
    # Construct MCP server URL from environment variables
    # This ensures the URL is always consistent with docker-compose.yml configuration
    # The URL is constructed from the same environment variables (MCP_SERVICE_NAME, MCP_PORT, MCP_PATH)
    # that are used in docker-compose.yml, ensuring tight coupling and preventing mismatches
    mcp_server_url = os.getenv("MCP_SERVER_URL")
    if not mcp_server_url:
        # Construct URL from individual components (same variables used in docker-compose.yml)
        mcp_service_name = os.getenv("MCP_SERVICE_NAME", "ecommerce-business-mcp")
        mcp_port = os.getenv("MCP_PORT", "3000")
        mcp_path = os.getenv("MCP_PATH", "/mcp")
        mcp_server_url = f"http://{mcp_service_name}:{mcp_port}{mcp_path}"
        logger.info(f"Constructed MCP server URL from components: {mcp_server_url}")
    else:
        logger.info(f"Using MCP server URL from MCP_SERVER_URL environment variable: {mcp_server_url}")
    
    tool_registry.register_mcp_server(mcp_server_url)
    
    return Agent(spec=spec, llm=llm, tool_registry=tool_registry)

