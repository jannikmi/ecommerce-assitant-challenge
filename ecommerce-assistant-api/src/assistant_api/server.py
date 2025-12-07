"""FastAPI HTTP server for the e-commerce assistant API."""

import logging
from contextlib import asynccontextmanager
from typing import Dict, Any

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse

from assistant_api.schemas.api import ChatRequest, ChatResponse
from assistant_api.agent_base.core import Agent, AgentResponse
from assistant_api.agent_base.exceptions import AgentBaseError, LLMError
from assistant_api.inference.openai_client import OpenAIClient
from assistant_api.settings.llm import LLMSettings
from assistant_api.agents.order_cancellation_agent import create_order_cancellation_agent
from assistant_api.agents.order_identification_agent import create_order_identification_agent
from assistant_api.schemas.order_identification import OrderIdentificationResponse

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for FastAPI app startup and shutdown.
    
    Initializes both OrderIdentificationAgent and OrderCancellationAgent instances,
    starts their MCP tool registries, and stores them in app state. On shutdown,
    gracefully stops all tool registries.
    
    Args:
        app: FastAPI application instance
        
    Yields:
        None (control is yielded to the application)
        
    Raises:
        Exception: If agent initialization fails, the exception is logged and re-raised
        to prevent the application from starting in an invalid state.
    """
    # Startup: Initialize both agent instances
    logger.info("Initializing agents and LLM client...")
    identification_agent = None
    cancellation_agent = None
    try:
        llm_settings = LLMSettings()
        llm = OpenAIClient(llm_settings)
        
        # Create both agents
        identification_agent = create_order_identification_agent(llm)
        cancellation_agent = create_order_cancellation_agent(llm)
        
        # Start the tool registries to connect to MCP server
        logger.info("Starting MCP tool registries...")
        await identification_agent.tool_registry.start()
        await cancellation_agent.tool_registry.start()
        
        # Store both agents in app state
        app.state.identification_agent = identification_agent
        app.state.cancellation_agent = cancellation_agent
        logger.info("Agents initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize agents: {e}", exc_info=True)
        raise
    
    yield
    
    # Shutdown: Cleanup MCP connections
    logger.info("Shutting down...")
    if identification_agent:
        try:
            await identification_agent.tool_registry.stop()
            logger.info("Identification agent tool registry stopped")
        except Exception as e:
            logger.warning(f"Error stopping identification agent tool registry: {e}", exc_info=True)
    if cancellation_agent:
        try:
            await cancellation_agent.tool_registry.stop()
            logger.info("Cancellation agent tool registry stopped")
        except Exception as e:
            logger.warning(f"Error stopping cancellation agent tool registry: {e}", exc_info=True)


app = FastAPI(
    title="E-commerce Assistant API",
    description="API for handling customer service inquiries via natural language",
    lifespan=lifespan
)


def _format_tool_calls(tool_calls: list[Dict[str, Any]]) -> list[Dict[str, Any]]:
    """Format tool calls from agent response to API response format.
    
    Converts tool calls from the internal agent format to the API response format,
    extracting only the relevant fields and handling errors appropriately.
    
    Agent format: { "tool": str, "input": Dict, "result": Any, "error": str, "id": str, ... }
    API format: { "tool": str, "input": Dict, "result": Any }
    
    Args:
        tool_calls: List of tool call dictionaries from agent response
        
    Returns:
        List of formatted tool call dictionaries for API response. If a tool call
        has an error, the result field will contain {"error": str} instead of the
        actual result.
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


def _transform_agent_response(
    agent_response: AgentResponse, 
    agent_name: str, 
    handover: str | None = None,
    combined_tool_calls: list[Dict[str, Any]] | None = None
) -> ChatResponse:
    """Transform AgentResponse to ChatResponse format.
    
    Args:
        agent_response: The agent response object containing response_data, agent_name, and tool_calls
        agent_name: Name of the agent that produced the response
        handover: Optional handover information (e.g., "OrderIdentificationAgent → OrderCancellationAgent")
        combined_tool_calls: Optional combined tool calls from multiple agents
        
    Returns:
        ChatResponse formatted for API with response message, agent name, tool calls, and handover info
        
    Raises:
        AttributeError: If agent_response.response_data doesn't have a 'message' attribute
    """
    # Extract user-facing message from structured output
    # Try to get the message attribute, with fallback to string representation
    response_message = getattr(
        agent_response.response_data, 
        "message", 
        str(agent_response.response_data)
    )
    
    # Format tool calls (use combined if provided, otherwise use agent's tool calls)
    if combined_tool_calls is not None:
        formatted_tool_calls = _format_tool_calls(combined_tool_calls)
    else:
        formatted_tool_calls = _format_tool_calls(agent_response.tool_calls)
    
    return ChatResponse(
        response=response_message,
        agent=agent_name,
        tool_calls=formatted_tool_calls,
        handover=handover
    )


@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest, http_request: Request) -> ChatResponse:
    """Handle chat requests and route to appropriate agents.
    
    The workflow:
    1. First calls OrderIdentificationAgent to identify the order
    2. If identification succeeds (status="success" and order_id present), calls OrderCancellationAgent
    3. If identification needs info or fails, returns identification response
    
    Args:
        request: ChatRequest containing session_id and message
        http_request: FastAPI Request object to access app state
        
    Returns:
        ChatResponse with agent response, tool calls, and metadata
        
    Raises:
        HTTPException: For various error conditions
    """
    try:
        # Retrieve agent instances from app state
        if not hasattr(http_request.app.state, "identification_agent") or not hasattr(http_request.app.state, "cancellation_agent"):
            logger.error("Agents not initialized in app state")
            raise HTTPException(
                status_code=500,
                detail="Agents not initialized. Server may still be starting up."
            )
        
        identification_agent: Agent = http_request.app.state.identification_agent
        cancellation_agent: Agent = http_request.app.state.cancellation_agent
        
        logger.info(f"Processing chat request for session_id={request.session_id}")
        
        # Step 1: Call OrderIdentificationAgent first
        # Pass default user_id (hardcoded per requirements) as structured input
        from assistant_api.schemas.order_identification import OrderIdentificationInput
        identification_input = OrderIdentificationInput(user_id="user123")
        
        identification_response = await identification_agent.run(
            session_id=request.session_id,
            task_input=request.message,
            structured_input=identification_input
        )
        
        identification_data: OrderIdentificationResponse = identification_response.response_data
        
        # Step 2: Check identification result
        if identification_data.status == "success" and identification_data.order_id:
            # Order identified successfully - proceed to cancellation
            logger.info(f"Order identified: {identification_data.order_id}, proceeding to cancellation")
            
            # Call OrderCancellationAgent with order_id as structured input
            from assistant_api.schemas.order_cancellation import OrderCancellationInput
            cancellation_input = OrderCancellationInput(order_id=identification_data.order_id)
            
            cancellation_response = await cancellation_agent.run(
                session_id=request.session_id,
                task_input=request.message,  # Pass original message for context
                structured_input=cancellation_input
            )
            
            # Combine tool calls from both agents
            combined_tool_calls = identification_response.tool_calls + cancellation_response.tool_calls
            
            # Transform to API response format with handover info
            chat_response = _transform_agent_response(
                cancellation_response,
                cancellation_response.agent_name,
                handover="OrderIdentificationAgent → OrderCancellationAgent",
                combined_tool_calls=combined_tool_calls
            )
            
            logger.info(
                f"Successfully processed request for session_id={request.session_id}, "
                f"order_id={identification_data.order_id}, "
                f"handover=OrderIdentificationAgent → OrderCancellationAgent"
            )
            
            return chat_response
        else:
            # Identification needs more info or failed - return identification response
            logger.info(
                f"Order identification status: {identification_data.status} "
                f"for session_id={request.session_id}"
            )
            
            chat_response = _transform_agent_response(
                identification_response,
                identification_response.agent_name
            )
            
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
async def health_check() -> dict[str, str]:
    """Health check endpoint for monitoring and load balancers.
    
    Returns:
        Dictionary with "status" key set to "healthy" if the service is operational.
    """
    return {"status": "healthy"}


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Custom exception handler for HTTP exceptions.
    
    Formats HTTP exceptions as JSON responses with consistent structure.
    
    Args:
        request: FastAPI Request object (unused but required by FastAPI)
        exc: HTTPException instance containing status_code and detail
        
    Returns:
        JSONResponse with the exception's status code and detail message
    """
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail}
    )

