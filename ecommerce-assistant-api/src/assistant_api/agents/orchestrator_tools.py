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
from assistant_api.schemas.order_cancellation import OrderCancellationInput

logger = logging.getLogger(__name__)


async def trigger_order_cancellation(
    session_id: str,
    user_id: str,
    product_name: Optional[str] = None,
    order_id: Optional[str] = None,
    identification_agent: Optional[Agent] = None,
    cancellation_agent: Optional[Agent] = None,
) -> str:
    """Trigger order cancellation workflow.
    
    This tool automatically handles order identification if order_id is not provided,
    then proceeds with cancellation. This guarantees that cancellation never executes
    without a valid order_id.
    
    Args:
        session_id: Session ID for maintaining conversational context
        user_id: User ID to search orders for
        product_name: Optional product name to identify order by
        order_id: Optional order ID (if provided, skips identification step)
        identification_agent: OrderIdentificationAgent instance (required)
        cancellation_agent: OrderCancellationAgent instance (required)
    
    Returns:
        JSON string with status and message fields
    
    Raises:
        ValueError: If required agents are not provided
    """
    if not identification_agent:
        raise ValueError("identification_agent is required")
    if not cancellation_agent:
        raise ValueError("cancellation_agent is required")
    
    # Step 1: Identify order if order_id is not provided
    if not order_id:
        logger.info(f"Order ID not provided, identifying order via OrderIdentificationAgent (session_id={session_id})")
        
        # Build identification input
        identification_input = OrderIdentificationInput(user_id=user_id)
        
        # Build task input for identification agent
        # Use product_name if provided, otherwise use a generic message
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
            
            identification_data: OrderIdentificationResponse = identification_response.response_data
            
            # Check if identification succeeded
            if identification_data.status != "success" or not identification_data.order_id:
                error_msg = identification_data.message or "Failed to identify order"
                logger.warning(f"Order identification failed: {error_msg} (session_id={session_id})")
                return json.dumps({
                    "status": "error",
                    "message": error_msg,
                    "error_code": identification_data.error_code
                })
            
            order_id = identification_data.order_id
            logger.info(f"Order identified: {order_id} (session_id={session_id})")
            
        except Exception as e:
            logger.error(f"Order identification failed with exception: {e} (session_id={session_id})", exc_info=True)
            return json.dumps({
                "status": "error",
                "message": f"Failed to identify order: {str(e)}"
            })
    
    # Step 2: Cancel the order
    logger.info(f"Proceeding with cancellation for order {order_id} (session_id={session_id})")
    
    cancellation_input = OrderCancellationInput(order_id=order_id)
    
    try:
        cancellation_response = await cancellation_agent.run(
            session_id=session_id,
            task_input=f"Cancel order {order_id}",
            structured_input=cancellation_input
        )
        
        cancellation_data = cancellation_response.response_data
        
        # Extract message from cancellation response
        result = {
            "status": cancellation_data.status,
            "message": cancellation_data.message,
            "order_id": cancellation_data.order_id
        }
        
        if cancellation_data.error_code:
            result["error_code"] = cancellation_data.error_code
        
        if cancellation_data.cancellation_result:
            result["cancellation_result"] = cancellation_data.cancellation_result
        
        logger.info(f"Cancellation completed with status: {cancellation_data.status} (session_id={session_id}, order_id={order_id})")
        return json.dumps(result)
        
    except Exception as e:
        logger.error(f"Order cancellation failed with exception: {e} (session_id={session_id}, order_id={order_id})", exc_info=True)
        return json.dumps({
            "status": "error",
            "message": f"Failed to cancel order: {str(e)}",
            "order_id": order_id
        })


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
    
    # Step 1: Identify order if order_id is not provided
    if not order_id:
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
            
            identification_data: OrderIdentificationResponse = identification_response.response_data
            
            if identification_data.status != "success" or not identification_data.order_id:
                error_msg = identification_data.message or "Failed to identify order"
                logger.warning(f"Order identification failed: {error_msg} (session_id={session_id})")
                return json.dumps({
                    "status": "error",
                    "message": error_msg,
                    "error_code": identification_data.error_code
                })
            
            order_id = identification_data.order_id
            logger.info(f"Order identified: {order_id} (session_id={session_id})")
            
        except Exception as e:
            logger.error(f"Order identification failed with exception: {e} (session_id={session_id})", exc_info=True)
            return json.dumps({
                "status": "error",
                "message": f"Failed to identify order: {str(e)}"
            })
    
    # Step 2: Get tracking information via MCP resource
    logger.info(f"Retrieving tracking information for order {order_id} (session_id={session_id})")
    
    try:
        # Call MCP resource: order-tracking://{user_id}/{order_id}
        tracking_result = await tool_registry.execute_tool(
            "read_order_tracking_resource",
            {"user_id": user_id, "order_id": order_id}
        )
        
        # Parse the result (MCP resource returns JSON string)
        if isinstance(tracking_result, str):
            tracking_data = json.loads(tracking_result)
        else:
            tracking_data = tracking_result
        
        # If result is None or empty, order not found
        if not tracking_data or tracking_data == "null":
            logger.warning(f"Tracking information not found for order {order_id} (session_id={session_id})")
            return json.dumps({
                "status": "error",
                "message": f"Tracking information not found for order {order_id}",
                "order_id": order_id
            })
        
        result = {
            "status": "success",
            "order_id": order_id,
            "tracking": tracking_data
        }
        
        logger.info(f"Tracking information retrieved successfully (session_id={session_id}, order_id={order_id})")
        return json.dumps(result)
        
    except Exception as e:
        logger.error(f"Failed to retrieve tracking information: {e} (session_id={session_id}, order_id={order_id})", exc_info=True)
        return json.dumps({
            "status": "error",
            "message": f"Failed to retrieve tracking information: {str(e)}",
            "order_id": order_id
        })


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
        return f"I apologize, but I encountered an error while retrieving product information: {str(e)}"

