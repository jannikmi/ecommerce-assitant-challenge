"""OrchestratorAgent implementation.

This agent classifies user intent and coordinates actions through high-level tools
that enforce correct workflows (e.g., automatic order identification).
"""

import os
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

from assistant_api.agent_base.spec import AgentSpec
from assistant_api.agent_base.core import Agent, AgentResponse
from assistant_api.agent_base.tools import ToolRegistry
from assistant_api.inference.llm_interface import LLMInterface
from assistant_api.schemas.orchestrator import OrchestratorResponse, OrchestratorInput
from assistant_api.settings.llm import LLMSettings
from assistant_api.agents.orchestrator_tools import (
    trigger_order_cancellation,
    get_order_tracking,
    get_product_information,
)


class OrchestratorAgent(Agent):
    """
    Custom Agent class that injects session_id into orchestrator tool arguments
    and tracks handovers from nested agent calls.
    
    Orchestrator tools need session_id to call other agents, but the LLM doesn't
    have access to session_id. This class overrides tool execution to inject
    session_id into tool arguments for orchestrator tools and tracks handovers
    from nested agent calls to build a handover chain.
    """
    
    def __init__(self, *args, **kwargs):
        """Initialize OrchestratorAgent with handover tracking."""
        super().__init__(*args, **kwargs)
        # Track handovers and nested tool calls per session
        # Key: session_id, Value: tuple of (handover_chain, nested_tool_calls)
        self._session_handovers: Dict[str, tuple[List[str], List[Dict[str, Any]]]] = {}
    
    async def _execute_single_tool(
        self, 
        session_id: str, 
        name: str, 
        args: Dict[str, Any], 
        log_entry: Dict[str, Any]
    ) -> str:
        """Executes a single tool and handles errors.
        
        For orchestrator tools (trigger_order_cancellation, get_order_tracking),
        injects session_id into the tool arguments and extracts handover information
        from tool results.
        
        Args:
            session_id: Session ID for maintaining conversational context
            name: Tool name
            args: Tool arguments
            log_entry: Tool call log entry
            
        Returns:
            Tool result as string
        """
        # Inject session_id for orchestrator tools that need it
        orchestrator_tools = {"trigger_order_cancellation", "get_order_tracking"}
        if name in orchestrator_tools:
            args["session_id"] = session_id
        
        # Call parent implementation
        result_str = await super()._execute_single_tool(session_id, name, args, log_entry)
        
        # Extract handover information from tool results (if present)
        # Tool results may contain _handover and _nested_tool_calls fields
        try:
            result_data = json.loads(result_str)
            if isinstance(result_data, dict):
                handover = result_data.pop("_handover", None)
                nested_tool_calls = result_data.pop("_nested_tool_calls", [])
                
                if handover or nested_tool_calls:
                    # Initialize session tracking if needed
                    if session_id not in self._session_handovers:
                        self._session_handovers[session_id] = ([], [])
                    
                    handover_chain, all_nested_tool_calls = self._session_handovers[session_id]
                    
                    # Add to handover chain
                    if handover:
                        # Parse handover chain (e.g., "Agent1 → Agent2")
                        if " → " in handover:
                            agents = handover.split(" → ")
                            handover_chain.extend(agents)
                        else:
                            handover_chain.append(handover)
                    
                    # Add nested tool calls
                    if nested_tool_calls:
                        all_nested_tool_calls.extend(nested_tool_calls)
                    
                    # Update result string without _handover and _nested_tool_calls
                    result_str = json.dumps(result_data)
                    log_entry["result"] = result_data
        except (json.JSONDecodeError, KeyError, TypeError):
            # Result is not JSON or doesn't contain handover info, continue normally
            pass
        
        return result_str
    
    def _handle_final_response(
        self,
        session_id: str,
        response: Any,  # LLMResponse
        tool_calls_log: List[Dict[str, Any]]
    ) -> AgentResponse:
        """Processes the final structured output from the LLM and includes handover chain.
        
        Overrides parent implementation to include handover chain and nested tool calls
        in the AgentResponse.
        
        Args:
            session_id: Session ID for maintaining conversational context
            response: LLMResponse containing parsed structured output
            tool_calls_log: List of tool call log entries
            
        Returns:
            AgentResponse with handover chain and combined tool calls
        """
        # Get base response from parent
        base_response = super()._handle_final_response(session_id, response, tool_calls_log)
        
        # Get handover chain and nested tool calls for this session
        handover_chain: List[str] = []
        nested_tool_calls: List[Dict[str, Any]] = []
        
        if session_id in self._session_handovers:
            handover_chain, nested_tool_calls = self._session_handovers[session_id]
            # Clean up session tracking
            del self._session_handovers[session_id]
        
        # Build handover string
        handover_str: Optional[str] = None
        if handover_chain:
            # Remove duplicates while preserving order
            seen = set()
            unique_chain = []
            for agent in handover_chain:
                if agent not in seen:
                    seen.add(agent)
                    unique_chain.append(agent)
            handover_str = " → ".join(unique_chain)
        
        # Combine orchestrator tool calls with nested tool calls
        combined_tool_calls = tool_calls_log + nested_tool_calls
        
        # Return AgentResponse with handover chain
        return AgentResponse(
            response_data=base_response.response_data,
            agent_name=base_response.agent_name,
            tool_calls=combined_tool_calls,
            handover=handover_str
        )


def get_orchestrator_agent_spec(llm_settings: LLMSettings) -> AgentSpec:
    """
    Get the AgentSpec for OrchestratorAgent (useful for testing or inspection).
    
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
        name="OrchestratorAgent",
        description="Orchestrates user requests by classifying intent and coordinating actions through high-level tools",
        prompt_template=Path(__file__).parent.parent / "prompts" / "orchestrator_agent.txt",
        response_model=OrchestratorResponse,
        input_model=OrchestratorInput,
        tools=[
            "trigger_order_cancellation",
            "get_order_tracking",
            "get_product_information",
        ],
        model_config=model_config,
        max_loops=5,
    )


def create_orchestrator_agent(
    llm: LLMInterface,
    identification_agent: Agent,
    rag_service: Any,  # RAGService type
) -> Agent:
    """
    Factory function to create an OrchestratorAgent instance.
    
    The agent is configured to:
    - Use the orchestrator prompt template
    - Return OrchestratorResponse structured output
    - Have access to orchestrator tools (trigger_order_cancellation, get_order_tracking, get_product_information)
    - Use LLM settings for model configuration
    
    The orchestrator tools are registered as local tools (not MCP tools) because
    they coordinate multiple agents/services and enforce workflow guarantees.
    
    Args:
        llm: The LLM interface to use for generating responses
        identification_agent: OrderIdentificationAgent instance (used by orchestrator tools)
        rag_service: RAGService instance (used by orchestrator tools)
        
    Returns:
        An Agent instance configured for orchestration
    """
    # Load LLM settings for model configuration
    llm_settings = LLMSettings()
    
    # Get the agent spec using the shared function
    spec = get_orchestrator_agent_spec(llm_settings)
    
    # Create and configure ToolRegistry
    tool_registry = ToolRegistry()
    
    # Register MCP server for tools that need it (e.g., get_order_tracking uses MCP resources)
    mcp_server_url = os.getenv("MCP_SERVER_URL")
    if not mcp_server_url:
        mcp_service_name = os.getenv("MCP_SERVICE_NAME", "ecommerce-business-mcp")
        mcp_port = os.getenv("MCP_PORT", "3000")
        mcp_path = os.getenv("MCP_PATH", "/mcp")
        mcp_server_url = f"http://{mcp_service_name}:{mcp_port}{mcp_path}"
        logger.info(f"Constructed MCP server URL from components: {mcp_server_url}")
    else:
        logger.info(f"Using MCP server URL from MCP_SERVER_URL environment variable: {mcp_server_url}")
    
    tool_registry.register_mcp_server(mcp_server_url)
    
    # Register orchestrator tools as local tools
    # These tools coordinate multiple agents/services and enforce workflow guarantees
    # Note: session_id will be injected by the agent at execution time
    
    # Tool 1: trigger_order_cancellation
    # Create a wrapper that will receive session_id from agent context
    async def trigger_order_cancellation_wrapper(user_id: str, product_name: str | None = None, order_id: str | None = None, **kwargs):
        # session_id is injected by the agent before calling this
        session_id = kwargs.get("session_id")
        if not session_id:
            raise ValueError("session_id is required but was not provided")
        return await trigger_order_cancellation(
            session_id=session_id,
            user_id=user_id,
            product_name=product_name,
            order_id=order_id,
            identification_agent=identification_agent,
            tool_registry=tool_registry,
        )
    
    tool_registry.register_local_tool(
        "trigger_order_cancellation",
        trigger_order_cancellation_wrapper,
        {
            "type": "function",
            "function": {
                "name": "trigger_order_cancellation",
                "description": "Triggers the order cancellation workflow. Automatically identifies the order if order_id is not provided, then cancels it. Use this when the user wants to cancel an order.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "user_id": {
                            "type": "string",
                            "description": "User ID to search orders for"
                        },
                        "product_name": {
                            "type": "string",
                            "description": "Optional product name to identify the order by. If provided and order_id is not provided, the tool will automatically identify the order using this product name."
                        },
                        "order_id": {
                            "type": "string",
                            "description": "Optional order ID (format: ORD-XXXX). If provided, the tool will skip order identification and proceed directly to cancellation."
                        }
                    },
                    "required": ["user_id"],
                    "additionalProperties": False
                }
            }
        }
    )
    
    # Tool 2: get_order_tracking
    async def get_order_tracking_wrapper(user_id: str, product_name: str | None = None, order_id: str | None = None, **kwargs):
        session_id = kwargs.get("session_id")
        if not session_id:
            raise ValueError("session_id is required but was not provided")
        return await get_order_tracking(
            session_id=session_id,
            user_id=user_id,
            product_name=product_name,
            order_id=order_id,
            identification_agent=identification_agent,
            tool_registry=tool_registry,
        )
    
    tool_registry.register_local_tool(
        "get_order_tracking",
        get_order_tracking_wrapper,
        {
            "type": "function",
            "function": {
                "name": "get_order_tracking",
                "description": "Retrieves order tracking information including estimated delivery date and shipping status. Automatically identifies the order if order_id is not provided. Use this when the user wants to track an order or check delivery status.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "user_id": {
                            "type": "string",
                            "description": "User ID to search orders for"
                        },
                        "product_name": {
                            "type": "string",
                            "description": "Optional product name to identify the order by. If provided and order_id is not provided, the tool will automatically identify the order using this product name."
                        },
                        "order_id": {
                            "type": "string",
                            "description": "Optional order ID (format: ORD-XXXX). If provided, the tool will skip order identification and proceed directly to retrieving tracking information."
                        }
                    },
                    "required": ["user_id"],
                    "additionalProperties": False
                }
            }
        }
    )
    
    # Tool 3: get_product_information
    tool_registry.register_local_tool(
        "get_product_information",
        lambda product_query: get_product_information(
            product_query=product_query,
            rag_service=rag_service,
        ),
        {
            "type": "function",
            "function": {
                "name": "get_product_information",
                "description": "Retrieves product information using the RAG service. Use this when the user asks questions about products.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "product_query": {
                            "type": "string",
                            "description": "User's product query or question"
                        }
                    },
                    "required": ["product_query"],
                    "additionalProperties": False
                }
            }
        }
    )
    
    logger.info("OrchestratorAgent created with 3 local tools registered")
    
    return OrchestratorAgent(spec=spec, llm=llm, tool_registry=tool_registry)

