"""FastAPI HTTP server for the e-commerce assistant API."""

import logging
from contextlib import asynccontextmanager
from typing import Dict, Any

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse

from src.schemas.api import ChatRequest, ChatResponse
from src.agent_base.core import Agent
from src.agent_base.exceptions import AgentBaseError, LLMError
from src.inference.openai_client import OpenAIClient
from src.settings.llm import LLMSettings
from src.agents.order_cancellation_agent import create_order_cancellation_agent

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for FastAPI app startup and shutdown."""
    # Startup: Initialize global agent instance
    logger.info("Initializing agent and LLM client...")
    agent = None
    try:
        llm_settings = LLMSettings()
        llm = OpenAIClient(llm_settings)
        agent = create_order_cancellation_agent(llm)
        
        # Start the tool registry to connect to MCP server
        logger.info("Starting MCP tool registry...")
        await agent.tool_registry.start()
        
        app.state.agent = agent
        logger.info("Agent initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize agent: {e}", exc_info=True)
        raise
    
    yield
    
    # Shutdown: Cleanup MCP connections
    logger.info("Shutting down...")
    if agent:
        try:
            await agent.tool_registry.stop()
            logger.info("MCP tool registry stopped")
        except Exception as e:
            logger.warning(f"Error stopping tool registry: {e}", exc_info=True)


app = FastAPI(
    title="E-commerce Assistant API",
    description="API for handling customer service inquiries via natural language",
    lifespan=lifespan
)


def _format_tool_calls(tool_calls: list[Dict[str, Any]]) -> list[Dict[str, Any]]:
    """Format tool calls from agent response to API response format.
    
    Agent format: { "tool": str, "input": Dict, "result": Any, "error": str, "id": str, ... }
    API format: { "tool": str, "input": Dict, "result": Any }
    
    If there's an error, the result will contain the error information.
    """
    formatted = []
    for tc in tool_calls:
        # If there's an error, include it in the result
        if "error" in tc:
            result = {"error": tc["error"]}
        else:
            result = tc.get("result")
        
        formatted.append({
            "tool": tc.get("tool", ""),
            "input": tc.get("input", {}),
            "result": result
        })
    return formatted


def _transform_agent_response(agent_response, agent_name: str) -> ChatResponse:
    """Transform AgentResponse to ChatResponse format."""
    # Extract user-facing message from structured output
    # Try to get the message attribute, with fallback to string representation
    response_message = getattr(
        agent_response.response_data, 
        "message", 
        str(agent_response.response_data)
    )
    
    # Format tool calls
    formatted_tool_calls = _format_tool_calls(agent_response.tool_calls)
    
    return ChatResponse(
        response=response_message,
        agent=agent_name,
        tool_calls=formatted_tool_calls,
        handover=None  # No orchestrator yet, so no handover
    )


@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest, http_request: Request) -> ChatResponse:
    """Handle chat requests and route to appropriate agent.
    
    Args:
        request: ChatRequest containing session_id and message
        http_request: FastAPI Request object to access app state
        
    Returns:
        ChatResponse with agent response, tool calls, and metadata
        
    Raises:
        HTTPException: For various error conditions
    """
    try:
        # Retrieve global agent instance from app state
        if not hasattr(http_request.app.state, "agent"):
            logger.error("Agent not initialized in app state")
            raise HTTPException(
                status_code=500,
                detail="Agent not initialized. Server may still be starting up."
            )
        
        agent: Agent = http_request.app.state.agent
        
        logger.info(f"Processing chat request for session_id={request.session_id}")
        
        # Run the agent
        agent_response = await agent.run(
            session_id=request.session_id,
            task_input=request.message
        )
        
        # Transform to API response format
        chat_response = _transform_agent_response(agent_response, agent_response.agent_name)
        
        logger.info(f"Successfully processed request for session_id={request.session_id}, agent={agent_response.agent_name}")
        
        return chat_response
        
    except LLMError as e:
        logger.error(f"LLM error: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"LLM error: {str(e)}"
        )
    except AgentBaseError as e:
        logger.error(f"Agent error: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Agent execution failed: {str(e)}"
        )
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        logger.error(f"Unexpected error in chat endpoint: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Custom exception handler for HTTP exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail}
    )
