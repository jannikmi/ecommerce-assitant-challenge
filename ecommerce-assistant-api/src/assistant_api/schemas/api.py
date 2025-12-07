"""Pydantic schemas for FastAPI request/response models."""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """Request model for POST /chat endpoint."""
    
    session_id: str = Field(
        ...,
        description="Session ID for maintaining conversational context across turns"
    )
    message: str = Field(
        ...,
        description="User message/query"
    )


class ChatResponse(BaseModel):
    """Response model for POST /chat endpoint."""
    
    response: str = Field(
        ...,
        description="User-facing message from the agent"
    )
    agent: str = Field(
        ...,
        description="Name of the agent that handled the request"
    )
    tool_calls: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="List of tool calls made during processing, with format: { 'tool': str, 'input': Dict, 'result': Any }"
    )
    handover: Optional[str] = Field(
        None,
        description="Agent handover chain showing which agents were involved in processing the request (e.g., 'OrderIdentificationAgent → OrderCancellationAgent'). None if no handover occurred."
    )

