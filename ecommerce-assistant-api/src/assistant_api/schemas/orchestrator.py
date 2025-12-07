"""Pydantic schemas for OrchestratorAgent structured input and output."""

from typing import Optional, Literal
from pydantic import BaseModel, Field


class OrchestratorInput(BaseModel):
    """Structured input for OrchestratorAgent.
    
    This model defines the input parameters that can be provided to the orchestrator.
    The user_id is passed as a structured field.
    """
    
    user_id: str = Field(
        ...,
        description="The user ID for the current session. Required for all operations."
    )


class OrchestratorResponse(BaseModel):
    """Structured response from OrchestratorAgent.
    
    This model defines the agent's output format for intent classification and
    action coordination. The orchestrator classifies user intent and coordinates
    actions through tools.
    """
    
    intent: Literal["order_cancellation", "order_tracking", "product_information", "other"] = Field(
        ...,
        description="The classified user intent. Must be one of: 'order_cancellation' (user wants to cancel an order), 'order_tracking' (user wants to track an order), 'product_information' (user wants product information), or 'other' (unclear or other intent)."
    )
    
    message: str = Field(
        ...,
        description="A user-facing message explaining the result or response. Should be clear, helpful, and conversational. This is the primary communication with the user."
    )
    
    action_taken: Optional[str] = Field(
        None,
        description="Optional description of the action that was taken (e.g., 'triggered_order_cancellation', 'retrieved_order_tracking', 'queried_product_information'). Set to None if no action was taken or if the intent is unclear."
    )

