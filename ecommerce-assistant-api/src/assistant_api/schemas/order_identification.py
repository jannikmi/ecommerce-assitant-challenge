"""Pydantic schemas for OrderIdentificationAgent structured input and output."""

from typing import Optional, Literal
from pydantic import BaseModel, Field


class OrderIdentificationInput(BaseModel):
    """Structured input for OrderIdentificationAgent.
    
    This model defines the input parameters that can be provided to the agent.
    The user_id is passed as a structured field rather than via prompt variables.
    """
    
    user_id: str = Field(
        ...,
        description="The user ID to search orders for. Required for all order identification operations."
    )


class OrderIdentificationResponse(BaseModel):
    """Structured response from OrderIdentificationAgent.
    
    This model defines the agent's output format for order identification tasks.
    The agent identifies orders from user input (order IDs or product names) and
    returns the identified order_id when successful.
    """
    
    status: Literal["success", "needs_info", "error"] = Field(
        ...,
        description="The status of the identification request. Must be one of: 'success' (order was identified), 'needs_info' (agent needs more information from user), or 'error' (identification failed)."
    )
    
    message: str = Field(
        ...,
        description="A user-facing message explaining the result or what information is needed. Should be clear, helpful, and conversational."
    )
    
    order_id: Optional[str] = Field(
        None,
        description="The identified order ID, if successful. Should be in format ORD-XXXX. Set to None if the order ID has not been identified yet."
    )
    
    requires_order_id: bool = Field(
        False,
        description="Set to True if the agent needs the user to provide an order ID to proceed. Set to False if the order ID is already known or not needed."
    )
    
    requires_product_name: bool = Field(
        False,
        description="Set to True if the agent needs the user to provide a product name to identify the order. Set to False if a product name is already known or not needed."
    )
    
    error_code: Optional[Literal["order_not_found", "invalid_order_id", "product_not_found"]] = Field(
        None,
        description="Structured error code for programmatic handling. Set when status is 'error'. Values: 'order_not_found' (order doesn't exist), 'invalid_order_id' (order ID format is invalid), 'product_not_found' (no order found matching the product name)."
    )

