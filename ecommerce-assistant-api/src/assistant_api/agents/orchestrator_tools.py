"""Orchestrator tools for coordinating order operations and product information.

These tools enforce correct workflows by automatically handling prerequisites
(like order identification) before executing actions.
"""

import json
import logging
from typing import Optional, Dict, Any

from assistant_api.agent_base.core import Agent
from assistant_api.agent_base.exceptions import AgentBaseError
from assistant_api.rag.service import RAGService
from assistant_api.schemas.order_identification import OrderIdentificationInput, OrderIdentificationResponse

logger = logging.getLogger(__name__)


def _extend_handover_chain(
    handover_chain: list[str],
    handover: str
) -> None:
    """Extend handover chain with a handover string (may be a chain or single agent).
    
    Args:
        handover_chain: List to extend with agent names (modified in-place)
        handover: Handover string, either a single agent name or a chain like "Agent1 → Agent2"
    """
    if " → " in handover:
        # Already a chain, append to our chain
        handover_chain.extend(handover.split(" → "))
    else:
        # Single agent, add to chain
        handover_chain.append(handover)


def _add_handover_to_result(
    result: Dict[str, Any],
    handover_chain: list[str],
    nested_tool_calls: list[Dict[str, Any]]
) -> None:
    """Add handover chain and nested tool calls to result dictionary.
    
    Args:
        result: Result dictionary to modify in-place
        handover_chain: List of agent names in the handover chain
        nested_tool_calls: List of nested tool calls from agents in the chain
    """
    if handover_chain:
        result["_handover"] = " → ".join(handover_chain)
        result["_nested_tool_calls"] = nested_tool_calls


async def _identify_order_if_needed(
    session_id: str,
    user_id: str,
    product_name: Optional[str],
    order_id: Optional[str],
    identification_agent: Agent,
    handover_chain: list[str],
    nested_tool_calls: list[Dict[str, Any]]
) -> tuple[Optional[str], Dict[str, Any] | None]:
    """Identify order if order_id is not provided.
    
    Calls OrderIdentificationAgent to find the order, tracks handovers and tool calls.
    
    Args:
        session_id: Session ID for maintaining conversational context
        user_id: User ID to search orders for
        product_name: Optional product name to identify order by
        order_id: Optional order ID (if provided, skips identification)
        identification_agent: OrderIdentificationAgent instance
        handover_chain: List to append agent names to (modified in-place)
        nested_tool_calls: List to append tool calls to (modified in-place)
    
    Returns:
        Tuple of (order_id, error_result_dict). If identification succeeds, returns
        (order_id, None). If identification fails, returns (None, error_result_dict).
        If order_id was already provided, returns (order_id, None) without calling agent.
    """
    if order_id:
        return order_id, None
    
    logger.info(f"Order ID not provided, identifying order via OrderIdentificationAgent (session_id={session_id})")
    
    identification_input = OrderIdentificationInput(user_id=user_id)
    
    if product_name:
        task_input = f"Find my order for {product_name}"
    else:
        task_input = "Find my order"
    
    try:
        identification_response = await identification_agent.run(
            session_id=session_id,
            task_input=task_input,
            structured_input=identification_input
        )
        
        # Track handover and collect tool calls
        handover_chain.append(identification_response.agent_name)
        nested_tool_calls.extend(identification_response.tool_calls)
        
        # If identification agent had a handover, include it in the chain
        if identification_response.handover:
            _extend_handover_chain(handover_chain, identification_response.handover)
        
        identification_data: OrderIdentificationResponse = identification_response.response_data
        
        # Check if identification succeeded
        if identification_data.status != "success" or not identification_data.order_id:
            error_msg = identification_data.message or "Failed to identify order"
            logger.warning(f"Order identification failed: {error_msg} (session_id={session_id})")
            result = {
                "status": "error",
                "message": error_msg,
                "error_code": identification_data.error_code
            }
            _add_handover_to_result(result, handover_chain, nested_tool_calls)
            return None, result
        
        identified_order_id = identification_data.order_id
        logger.info(f"Order identified: {identified_order_id} (session_id={session_id})")
        return identified_order_id, None
        
    except Exception as e:
        logger.error(f"Order identification failed with exception: {e} (session_id={session_id})", exc_info=True)
        result = {
            "status": "error",
            "message": f"Failed to identify order: {str(e)}"
        }
        _add_handover_to_result(result, handover_chain, nested_tool_calls)
        return None, result


async def trigger_order_cancellation(
    session_id: str,
    user_id: str,
    product_name: Optional[str] = None,
    order_id: Optional[str] = None,
    identification_agent: Optional[Agent] = None,
    tool_registry: Optional[Any] = None,
) -> str:
    """Trigger order cancellation workflow.
    
    This tool automatically handles order identification if order_id is not provided,
    then proceeds with cancellation via MCP tool. This guarantees that cancellation never executes
    without a valid order_id.
    
    Args:
        session_id: Session ID for maintaining conversational context
        user_id: User ID to search orders for
        product_name: Optional product name to identify order by
        order_id: Optional order ID (if provided, skips identification step)
        identification_agent: OrderIdentificationAgent instance (required)
        tool_registry: ToolRegistry instance for MCP calls (required)
    
    Returns:
        JSON string with status and message fields
    
    Raises:
        ValueError: If required dependencies are not provided
    """
    if not identification_agent:
        raise ValueError("identification_agent is required")
    if not tool_registry:
        raise ValueError("tool_registry is required")
    
    # Track handovers and nested tool calls
    handover_chain: list[str] = []
    nested_tool_calls: list[Dict[str, Any]] = []
    
    # Step 1: Identify order if order_id is not provided
    identified_order_id, error_result = await _identify_order_if_needed(
        session_id=session_id,
        user_id=user_id,
        product_name=product_name,
        order_id=order_id,
        identification_agent=identification_agent,
        handover_chain=handover_chain,
        nested_tool_calls=nested_tool_calls
    )
    
    if error_result:
        return json.dumps(error_result)
    
    order_id = identified_order_id
    
    # Step 2: Cancel the order via MCP tool
    logger.info(f"Proceeding with cancellation for order {order_id} (session_id={session_id})")
    
    try:
        # Call MCP tool: cancel_order
        cancel_tool_input = {"input": {"order_id": order_id}}
        cancellation_result = await tool_registry.execute_tool(
            "cancel_order",
            cancel_tool_input
        )
        
        # Track MCP tool call in nested tool calls
        nested_tool_calls.append({
            "tool": "cancel_order",
            "input": cancel_tool_input,
            "result": cancellation_result
        })
        
        # Parse the result (MCP tool returns CancelOrderResponse)
        if isinstance(cancellation_result, str):
            cancellation_data = json.loads(cancellation_result)
        else:
            cancellation_data = cancellation_result
        
        # Build result from MCP response
        result = {
            "status": cancellation_data.get("status", "error"),
            "message": cancellation_data.get("message", "Unknown error"),
            "order_id": order_id
        }
        
        if cancellation_data.get("error_code"):
            result["error_code"] = cancellation_data["error_code"]
        
        # Include handover chain and nested tool calls in result
        _add_handover_to_result(result, handover_chain, nested_tool_calls)
        
        logger.info(f"Cancellation completed with status: {result['status']} (session_id={session_id}, order_id={order_id})")
        return json.dumps(result)
        
    except Exception as e:
        logger.error(f"Order cancellation failed with exception: {e} (session_id={session_id}, order_id={order_id})", exc_info=True)
        # Return user-friendly error message without exposing internal error details
        result = {
            "status": "error",
            "message": "I encountered an issue while processing your cancellation request. Please try again.",
            "order_id": order_id,
            "error_code": "cancellation_failed"
        }
        _add_handover_to_result(result, handover_chain, nested_tool_calls)
        return json.dumps(result)


async def get_order_tracking(
    session_id: str,
    user_id: str,
    product_name: Optional[str] = None,
    order_id: Optional[str] = None,
    identification_agent: Optional[Agent] = None,
    tool_registry: Optional[Any] = None,
) -> str:
    """Get order tracking information.
    
    This tool automatically handles order identification if order_id is not provided,
    then retrieves tracking information. This guarantees that tracking never executes
    without a valid order_id.
    
    Args:
        session_id: Session ID for maintaining conversational context
        user_id: User ID to search orders for
        product_name: Optional product name to identify order by
        order_id: Optional order ID (if provided, skips identification step)
        identification_agent: OrderIdentificationAgent instance (required)
        tool_registry: ToolRegistry instance for MCP calls (required)
    
    Returns:
        JSON string with tracking information (estimated_delivery_date, shipping_status, etc.)
    
    Raises:
        ValueError: If required dependencies are not provided
    """
    if not identification_agent:
        raise ValueError("identification_agent is required")
    if not tool_registry:
        raise ValueError("tool_registry is required")
    
    # Track handovers and nested tool calls
    handover_chain: list[str] = []
    nested_tool_calls: list[Dict[str, Any]] = []
    
    # Step 1: Identify order if order_id is not provided
    identified_order_id, error_result = await _identify_order_if_needed(
        session_id=session_id,
        user_id=user_id,
        product_name=product_name,
        order_id=order_id,
        identification_agent=identification_agent,
        handover_chain=handover_chain,
        nested_tool_calls=nested_tool_calls
    )
    
    if error_result:
        return json.dumps(error_result)
    
    order_id = identified_order_id
    
    # Step 2: Get tracking information via MCP resource
    logger.info(f"Retrieving tracking information for order {order_id} (session_id={session_id})")
    
    try:
        # Call MCP resource: order-tracking://{user_id}/{order_id}
        tracking_tool_input = {"user_id": user_id, "order_id": order_id}
        tracking_result = await tool_registry.execute_tool(
            "read_order_tracking_resource",
            tracking_tool_input
        )
        
        # Track MCP tool call in nested tool calls
        nested_tool_calls.append({
            "tool": "read_order_tracking_resource",
            "input": tracking_tool_input,
            "result": tracking_result
        })
        
        # Parse the result (MCP resource returns JSON string)
        if isinstance(tracking_result, str):
            tracking_data = json.loads(tracking_result)
        else:
            tracking_data = tracking_result
        
        # If result is None or empty, order not found
        if not tracking_data or tracking_data == "null":
            logger.warning(f"Tracking information not found for order {order_id} (session_id={session_id})")
            result = {
                "status": "error",
                "message": f"Tracking information not found for order {order_id}",
                "order_id": order_id
            }
            _add_handover_to_result(result, handover_chain, nested_tool_calls)
            return json.dumps(result)
        
        result = {
            "status": "success",
            "order_id": order_id,
            "tracking": tracking_data
        }
        
        _add_handover_to_result(result, handover_chain, nested_tool_calls)
        
        logger.info(f"Tracking information retrieved successfully (session_id={session_id}, order_id={order_id})")
        return json.dumps(result)
        
    except Exception as e:
        logger.error(f"Failed to retrieve tracking information: {e} (session_id={session_id}, order_id={order_id})", exc_info=True)
        # Return user-friendly error message without exposing internal error details
        result = {
            "status": "error",
            "message": "I encountered an issue while retrieving tracking information. Please try again.",
            "order_id": order_id,
            "error_code": "tracking_retrieval_failed"
        }
        _add_handover_to_result(result, handover_chain, nested_tool_calls)
        return json.dumps(result)


async def get_product_information(
    product_query: str,
    rag_service: Optional[RAGService] = None,
) -> str:
    """Get product information using RAG service.
    
    This tool queries product information without requiring any prerequisites.
    
    Args:
        product_query: User's product query/question
        rag_service: RAGService instance (required)
    
    Returns:
        Product information response as a string
    
    Raises:
        ValueError: If RAGService is not provided
    """
    if not rag_service:
        raise ValueError("rag_service is required")
    
    logger.info(f"Querying product information: {product_query[:50]}...")
    
    try:
        response = await rag_service.query(product_query)
        logger.info("Product information query completed successfully")
        return response
        
    except Exception as e:
        logger.error(f"Failed to query product information: {e}", exc_info=True)
        # Return user-friendly error message without exposing internal error details
        return "I apologize, but I encountered an issue while retrieving product information. Please try again."

