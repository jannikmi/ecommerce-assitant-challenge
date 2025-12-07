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
from assistant_api.agents.orchestrator_agent import create_orchestrator_agent
from assistant_api.rag.service import RAGService
from pathlib import Path

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for FastAPI app startup and shutdown.
    
    Initializes all agents (OrderIdentificationAgent, OrderCancellationAgent, OrchestratorAgent),
    RAGService, starts their MCP tool registries, and stores them in app state. On shutdown,
    gracefully stops all tool registries.
    
    Args:
        app: FastAPI application instance
        
    Yields:
        None (control is yielded to the application)
        
    Raises:
        Exception: If agent initialization fails, the exception is logged and re-raised
        to prevent the application from starting in an invalid state.
    """
    # Startup: Initialize all agents and services
    logger.info("Initializing agents, services, and LLM client...")
    identification_agent = None
    cancellation_agent = None
    orchestrator_agent = None
    rag_service = None
    try:
        llm_settings = LLMSettings()
        llm = OpenAIClient(llm_settings)
        
        # Create identification and cancellation agents (used by orchestrator tools)
        identification_agent = create_order_identification_agent(llm)
        cancellation_agent = create_order_cancellation_agent(llm)
        
        # Start their tool registries to connect to MCP server
        logger.info("Starting MCP tool registries for identification and cancellation agents...")
        await identification_agent.tool_registry.start()
        await cancellation_agent.tool_registry.start()
        
        # Create RAGService for product information
        logger.info("Initializing RAGService...")
        from assistant_api.agent_base.tools import ToolRegistry as RAGToolRegistry
        rag_tool_registry = RAGToolRegistry()
        
        # Register MCP server for RAGService
        import os
        mcp_server_url = os.getenv("MCP_SERVER_URL")
        if not mcp_server_url:
            mcp_service_name = os.getenv("MCP_SERVICE_NAME", "ecommerce-business-mcp")
            mcp_port = os.getenv("MCP_PORT", "3000")
            mcp_path = os.getenv("MCP_PATH", "/mcp")
            mcp_server_url = f"http://{mcp_service_name}:{mcp_port}{mcp_path}"
        
        rag_tool_registry.register_mcp_server(mcp_server_url)
        await rag_tool_registry.start()
        
        product_info_prompt_path = Path(__file__).parent.parent / "prompts" / "product_information.txt"
        rag_service = RAGService(
            llm=llm,
            tool_registry=rag_tool_registry,
            prompt_template_path=product_info_prompt_path
        )
        
        # Create orchestrator agent with all dependencies
        logger.info("Creating orchestrator agent...")
        orchestrator_agent = create_orchestrator_agent(
            llm=llm,
            identification_agent=identification_agent,
            cancellation_agent=cancellation_agent,
            rag_service=rag_service
        )
        
        # Start orchestrator agent's tool registry (includes MCP server for tracking)
        await orchestrator_agent.tool_registry.start()
        
        # Store all agents and services in app state
        app.state.identification_agent = identification_agent
        app.state.cancellation_agent = cancellation_agent
        app.state.orchestrator_agent = orchestrator_agent
        app.state.rag_service = rag_service
        logger.info("All agents and services initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize agents: {e}", exc_info=True)
        raise
    
    yield
    
    # Shutdown: Cleanup MCP connections
    logger.info("Shutting down...")
    if orchestrator_agent:
        try:
            await orchestrator_agent.tool_registry.stop()
            logger.info("Orchestrator agent tool registry stopped")
        except Exception as e:
            logger.warning(f"Error stopping orchestrator agent tool registry: {e}", exc_info=True)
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
    if rag_service:
        try:
            await rag_service.tool_registry.stop()
            logger.info("RAG service tool registry stopped")
        except Exception as e:
            logger.warning(f"Error stopping RAG service tool registry: {e}", exc_info=True)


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
    """Handle chat requests via the orchestrator agent.
    
    The orchestrator agent classifies user intent and coordinates actions through
    high-level tools that enforce correct workflows (e.g., automatic order identification).
    
    Args:
        request: ChatRequest containing session_id and message
        http_request: FastAPI Request object to access app state
        
    Returns:
        ChatResponse with agent response, tool calls, and metadata
        
    Raises:
        HTTPException: For various error conditions
    """
    try:
        # Retrieve orchestrator agent from app state
        if not hasattr(http_request.app.state, "orchestrator_agent"):
            logger.error("Orchestrator agent not initialized in app state")
            raise HTTPException(
                status_code=500,
                detail="Orchestrator agent not initialized. Server may still be starting up."
            )
        
        orchestrator_agent: Agent = http_request.app.state.orchestrator_agent
        
        logger.info(f"Processing chat request for session_id={request.session_id}")
        
        # Call orchestrator agent with user_id as structured input
        from assistant_api.schemas.orchestrator import OrchestratorInput
        orchestrator_input = OrchestratorInput(user_id="user123")  # Hardcoded per requirements
        
        orchestrator_response = await orchestrator_agent.run(
            session_id=request.session_id,
            task_input=request.message,
            structured_input=orchestrator_input
        )
        
        # Transform to API response format
        chat_response = _transform_agent_response(
            orchestrator_response,
            orchestrator_response.agent_name
        )
        
        logger.info(
            f"Successfully processed request for session_id={request.session_id}, "
            f"agent={orchestrator_response.agent_name}"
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

