"""Pydantic schemas for OrderCancellationAgent structured output."""

from typing import Optional, Dict, Any
from pydantic import BaseModel, Field


class OrderCancellationResponse(BaseModel):
    """Structured response from OrderCancellationAgent.
    
    This model defines the agent's output format, guiding the LLM to produce
    predictable, structured responses that can be easily processed by the API.
    """
    
    status: str = Field(
        ...,
        description="The status of the cancellation request. Must be one of: 'success' (order was cancelled), 'error' (cancellation failed), or 'needs_info' (agent needs more information from user)."
    )
    
    message: str = Field(
        ...,
        description="A user-facing message explaining the result or what information is needed. Should be clear, helpful, and conversational."
    )
    
    order_id: Optional[str] = Field(
        None,
        description="The order ID being processed, if known. Should be in format ORD-XXXX. Set to None if the order ID has not been identified yet."
    )
    
    requires_order_id: bool = Field(
        False,
        description="Set to True if the agent needs the user to provide an order ID to proceed. Set to False if the order ID is already known or not needed."
    )
    
    requires_product_name: bool = Field(
        False,
        description="Set to True if the agent needs the user to provide a product name to identify the order. Set to False if a product name is already known or not needed."
    )
    
    cancellation_result: Optional[Dict[str, Any]] = Field(
        None,
        description="The result dictionary from the cancel_order tool call, if the cancellation was attempted. Contains 'status' and 'message' keys. Set to None if no cancellation attempt was made yet."
    )

