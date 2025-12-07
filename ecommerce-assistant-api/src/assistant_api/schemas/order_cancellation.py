"""Pydantic schemas for OrderCancellationAgent structured output."""

from typing import Optional, Dict, Any, Literal
from pydantic import BaseModel, Field


class OrderCancellationResponse(BaseModel):
    """Structured response from OrderCancellationAgent.
    
    This model defines the agent's output format, guiding the LLM to produce
    predictable, structured responses that can be easily processed by the API.
    """
    
    status: Literal["success", "error"] = Field(
        ...,
        description="The status of the cancellation request. Must be one of: 'success' (order was cancelled) or 'error' (cancellation failed)."
    )
    
    message: str = Field(
        ...,
        description="A user-facing message explaining the result or what information is needed. Should be clear, helpful, and conversational."
    )
    
    order_id: Optional[str] = Field(
        None,
        description="The order ID being processed. Should be in format ORD-XXXX. This is typically provided via prompt variables when the agent is called after order identification."
    )
    
    cancellation_result: Optional[Dict[str, Any]] = Field(
        None,
        description="The result dictionary from the cancel_order tool call, if the cancellation was attempted. Contains 'status', 'message', and 'error_code' keys. Set to None if no cancellation attempt was made yet."
    )
    
    error_code: Optional[Literal["order_not_found", "order_not_cancellable", "invalid_order_id", "missing_order_id"]] = Field(
        None,
        description="Structured error code for programmatic handling. Set when status is 'error'. Values: 'order_not_found' (order doesn't exist), 'order_not_cancellable' (order exists but can't be cancelled), 'invalid_order_id' (order ID format is invalid), 'missing_order_id' (order ID was not provided). This should match the error_code from cancellation_result if available."
    )

