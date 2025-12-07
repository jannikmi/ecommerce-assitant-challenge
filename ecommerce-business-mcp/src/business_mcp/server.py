"""
MCP Server for E-commerce Business Logic

This module implements a Model Context Protocol (MCP) server using the OFFICIAL MCP Python SDK.

IMPORTANT: OFFICIAL SDK ONLY
=============================
This project uses ONLY the official MCP Python SDK:
- Package: mcp (from https://github.com/modelcontextprotocol/python-sdk)
- FastMCP: mcp.server.fastmcp (part of the official SDK, not a separate library)
- Dependency: mcp[cli]>=1.23.1

DO NOT use any unofficial MCP implementations or third-party FastMCP libraries.

ARCHITECTURE NOTES:
===================

1. LIFESPAN MANAGEMENT:
   - We use `run_streamable_http_async()` instead of manually creating `streamable_http_app()`
   - Reason: `streamable_http_app()` creates its own internal lifespan that ignores the FastMCP
     lifespan, causing session manager initialization issues
   - `run_streamable_http_async()` properly uses `mcp_lifespan` and handles session manager internally

2. HOST VALIDATION:
   - Docker containers use service names as hostnames (e.g., `ecommerce-business-mcp:3001`)
   - Streamable HTTP transport validates Host headers for security
   - Solution: Configure `TransportSecuritySettings` with `allowed_hosts=['*']` for Docker networks

3. SESSION MANAGER:
   - Created lazily when `streamable_http_app()` is called
   - Must be running for MCP protocol requests to work
   - `run_streamable_http_async()` ensures it's initialized before requests arrive

See MCP_SERVER_ARCHITECTURE.md for detailed documentation.
"""

# Official MCP Python SDK imports
# FastMCP is part of the official SDK: https://github.com/modelcontextprotocol/python-sdk
from mcp.server.fastmcp import FastMCP, Context
from mcp.server.transport_security import TransportSecuritySettings, TransportSecurityMiddleware
from business_mcp import orders, products
from shared.schemas.order import Order
from shared.schemas.mcp_tools import CancelOrderInput, CancelOrderResponse, FindOrderByProductInput, GetOrderResourceInput, GetUserOrdersResourceInput, GetOrderTrackingResourceInput, OrderTracking, GetProductInfoInput, GetProductInfoResponse
from business_mcp.mock_db import Database
from shared.schemas.context import AppContext
from contextlib import asynccontextmanager
from typing import AsyncIterator, List, Optional
from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.responses import JSONResponse
import os

# Database instance managed by the lifespan context manager
_db: Database | None = None

@asynccontextmanager
async def mcp_lifespan(server: FastMCP) -> AsyncIterator[None]:
    """Lifespan for FastMCP that manages database.
    
    This lifespan is used by FastMCP for all transports (stdio, SSE, streamable-http).
    It initializes the database so tools and resources can access it.
    
    IMPORTANT ARCHITECTURE DECISION:
    ================================
    
    For streamable HTTP transport, we use `run_streamable_http_async()` which:
    1. Calls this lifespan for database management
    2. Creates its own internal lifespan that handles `session_manager.run()`
    
    DO NOT try to access `server.session_manager` here - it's created lazily and
    only available after `streamable_http_app()` is called. The session manager
    is handled automatically by `run_streamable_http_async()`.
    
    WHY NOT USE streamable_http_app() DIRECTLY?
    -------------------------------------------
    - `streamable_http_app()` creates its own lifespan: `lambda app: self.session_manager.run()`
    - This internal lifespan IGNORES the FastMCP lifespan (this function)
    - Manually replacing `router.lifespan_context` doesn't work because Starlette
      builds the middleware stack early
    - Result: Session manager task group not initialized → "Task group is not initialized" error
    
    SOLUTION: Use `run_streamable_http_async()` which properly coordinates both lifespans.
    """
    import logging
    logger = logging.getLogger(__name__)
    logger.info("Starting mcp_lifespan - initializing database")
    
    global _db
    _db = Database()
    await _db.connect()
    logger.info("Database connected")
    
    try:
        # Just yield - session_manager is handled by streamable_http_app()'s lifespan
        # which is created internally by run_streamable_http_async()
        yield
    finally:
        logger.info("Shutting down - disconnecting database")
        await _db.disconnect()
        _db = None

# NOTE: We previously had a streamable_app_lifespan function for manually managing
# the lifespan when using streamable_http_app(). However, we now use run_streamable_http_async()
# which handles this automatically. The streamable_app_lifespan is no longer needed.

# Configure FastMCP with transport_security settings to allow Docker service names
# ==============================================================================
# PROBLEM: Docker containers communicate using service names as hostnames
# (e.g., `ecommerce-business-mcp:3001`), but streamable HTTP transport validates
# Host headers for security, causing "421 Misdirected Request" errors.
#
# SOLUTION: Configure TransportSecuritySettings with allowed_hosts=['*'] for
# Docker internal networks. The wildcard is safe because Docker networks are isolated.
#
# See: https://modelcontextprotocol.io/specification/2025-06-18/basic/transports
# ==============================================================================
transport_security = TransportSecuritySettings(
    allowed_hosts=[
        "*",  # Allow all hosts (safe in Docker internal network)
        "ecommerce-business-mcp:*",  # Explicitly allow service name
        "localhost:*",  # Allow localhost
        "127.0.0.1:*",  # Allow localhost IP
    ],
    enable_dns_rebinding_protection=False,  # Disable to allow Docker service names
)

# Configure FastMCP with host/port from environment variables
# These will be used by run() method if we use it
mcp_host = os.getenv("MCP_HOST", "0.0.0.0")
mcp_port = int(os.getenv("MCP_PORT", "3000"))

mcp = FastMCP(
    "EcommerceBusinessLogic", 
    lifespan=mcp_lifespan,  # This lifespan manages the database
    json_response=True,
    transport_security=transport_security,
    host=mcp_host,
    port=mcp_port
)

@asynccontextmanager
async def app_lifespan(app: Starlette) -> AsyncIterator[dict]:
    """Manage application lifecycle with type-safe context for Starlette app.
    
    When mounting streamable_http_app() in another Starlette app, the mounted app's
    lifespan doesn't run automatically. We need to run the session_manager here
    to ensure the streamable HTTP transport works correctly.
    """
    global _db
    _db = Database()
    await _db.connect()
    try:
        # Run the MCP session manager - this is required for streamable_http_app() to work
        # When mounted in another app, the streamable app's lifespan doesn't run,
        # so we need to run it here
        async with mcp.session_manager.run():
            # Starlette expects a dictionary for app state
            yield {"db": _db}
    finally:
        await _db.disconnect()
        _db = None

def _get_db() -> Database:
    """Get the database instance from the lifespan context."""
    if _db is None:
        raise RuntimeError("Database not initialized. Ensure lifespan is active.")
    return _db

@mcp.tool()
def cancel_order(input: CancelOrderInput) -> CancelOrderResponse:
    """
    Cancels an order given its ID. This tool performs all validation and business rule checks.
    
    The tool will:
    - Validate that the order ID format is correct (must be ORD-XXXX where XXXX are digits)
    - Check if the order exists in the database
    - Validate cancellation eligibility:
      * Order status must be 'pending'
      * Order must have been placed within the cancellation window (default: 24 hours)
    - Execute the cancellation and update the order status to 'cancelled'
    
    Returns a CancelOrderResponse with 'status' ('success' or 'error') and a detailed 'message'.
    Error messages include specific reasons why cancellation failed (e.g., order too old, wrong status)
    along with the cancellation window hours for reference.
    
    :param input: A Pydantic model containing the order_id (must be in format ORD-XXXX).
    :return: A CancelOrderResponse model with 'status' and 'message' fields indicating the result of the cancellation.
    """
    # Access database from lifespan context
    db: Database = _get_db()
    return orders.cancel_order(db, input.order_id)

@mcp.tool()
def find_order_by_product(input: FindOrderByProductInput) -> Optional[Order]:
    """
    Finds an order for a given user that contains a product with a name that matches the provided product name.
    
    This tool uses fuzzy string matching to find orders containing products with similar names.
    It searches through all orders for the specified user and finds orders containing a product
    with a name matching the provided product_name (fuzzy match threshold: 80%).
    
    If multiple orders contain the same or similar product, this tool returns the latest order
    (the one with the most recent order_date). This ensures that when a user mentions a product,
    the most recent order containing that product is selected for cancellation.
    
    :param input: A Pydantic model containing user_id and product_name.
    :return: The Order Pydantic model (latest matching order if multiple matches) if found, None otherwise.
    """
    # Access database from lifespan context
    db: Database = _get_db()
    return orders.find_order_by_product(db, input.user_id, input.product_name)

@mcp.tool()
def get_product_info(input: GetProductInfoInput) -> GetProductInfoResponse:
    """
    Retrieves product information using fuzzy matching on product names.
    
    This tool searches through product information files and uses fuzzy string matching
    to find the most relevant products based on the user's query. It returns the
    concatenated content from the top k matching product files along with metadata
    about which files matched and their similarity scores.
    
    The fuzzy matching threshold is set lower (60%) than order matching to allow
    for more flexible product queries. This tool is useful for answering product-related
    questions and providing product information to users.
    
    :param input: A Pydantic model containing product_query and top_k.
    :return: A GetProductInfoResponse model with product information, matched files, and scores.
    """
    product_information, matched_files, match_scores = products.get_product_info(
        input.product_query, 
        input.top_k
    )
    
    return GetProductInfoResponse(
        product_information=product_information,
        matched_files=matched_files,
        match_scores=match_scores
    )

@mcp.resource("orders://{user_id}/{order_id}")
def get_order_resource(user_id: str, order_id: str) -> Order | None:
    """
    Retrieves a specific order by order ID for a given user.
    
    This resource returns the full order details including:
    - Order ID, user ID, order date, and status
    - List of products in the order (product_id, name, quantity, price)
    
    The resource validates that the order belongs to the specified user before returning it.
    This is useful for retrieving order details when the user knows the order ID.
    
    :param user_id: The user ID that owns the order.
    :param order_id: The order ID (must be in format ORD-XXXX).
    :return: The Order Pydantic model if found and belonging to the user, None otherwise.
    """
    # Validate and type-check using Pydantic schema
    input_data = GetOrderResourceInput(user_id=user_id, order_id=order_id)
    
    # Access database from lifespan context
    db: Database = _get_db()
    order = db.get_order(input_data.order_id)
    if order and order.user_id == input_data.user_id:
        return order
    return None

@mcp.resource("orders://{user_id}")
def get_user_orders_resource(user_id: str) -> List[Order]:
    """
    Retrieves all orders for a given user.
    
    This resource returns a list of all orders belonging to the specified user.
    Each order includes full details: order ID, order date, status, and all products.
    
    This is useful for:
    - Finding orders when the user doesn't know the order ID
    - Listing all orders to help identify which one to cancel
    - Finding the latest order containing a specific product
    
    :param user_id: The user ID.
    :return: A list of Order Pydantic models for the user, ordered by creation (if applicable).
    """
    # Validate and type-check using Pydantic schema
    input_data = GetUserOrdersResourceInput(user_id=user_id)
    
    # Access database from lifespan context
    db: Database = _get_db()
    user_orders = db.get_orders_by_user(input_data.user_id)
    return user_orders

@mcp.resource("order-tracking://{user_id}/{order_id}")
def get_order_tracking_resource(user_id: str, order_id: str) -> OrderTracking | None:
    """
    Retrieves order tracking information for a specific order by order ID for a given user.
    
    This resource returns order tracking details including:
    - Order ID and user ID
    - Estimated delivery date (calculated dynamically as order_date + expected_delivery_days)
    - Shipping status (mapped from order status: pending→pending, shipped→in_transit, 
      delivered→delivered, cancelled→cancelled)
    - Original order date for reference
    
    The resource validates that the order exists and belongs to the specified user before 
    returning tracking information. This is useful for checking delivery status and 
    estimated delivery dates.
    
    :param user_id: The user ID that owns the order.
    :param order_id: The order ID (must be in format ORD-XXXX).
    :return: The OrderTracking Pydantic model if found and belonging to the user, None otherwise.
    """
    # Validate and type-check using Pydantic schema
    input_data = GetOrderTrackingResourceInput(user_id=user_id, order_id=order_id)
    
    # Access database from lifespan context
    db: Database = _get_db()
    return orders.get_order_tracking(db, input_data.user_id, input_data.order_id)

# Add health endpoint using FastMCP's custom_route decorator
# This is the standard way to add custom routes to FastMCP
# The route will be included when using run() or streamable_http_app()
from starlette.responses import JSONResponse
from starlette.requests import Request

@mcp.custom_route("/health", methods=["GET"])
async def health_check(request: Request) -> JSONResponse:
    """Health check endpoint for Docker and monitoring."""
    return JSONResponse({"status": "healthy"})

# Export app for testing purposes
# For testing, we can use streamable_http_app() even though we don't use it in production
# The test fixtures will handle the lifespan management appropriately
# IMPORTANT: This must be called AFTER all decorators (@mcp.tool, @mcp.resource, @mcp.custom_route)
# are evaluated, so that all routes are registered in the app
app = mcp.streamable_http_app()

# Verify settings are applied (for debugging)
if hasattr(mcp, 'settings') and hasattr(mcp.settings, 'transport_security'):
    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"MCP transport_security allowed_hosts: {mcp.settings.transport_security.allowed_hosts}")
    logger.info(f"MCP configured with host={mcp_host}, port={mcp_port}")

# ==============================================================================
# SERVER STARTUP - CRITICAL ARCHITECTURE DECISION
# ==============================================================================
# 
# WHY run_streamable_http_async() INSTEAD OF streamable_http_app()?
# -------------------------------------------------------------------
# 
# ❌ WRONG APPROACH (causes "Task group is not initialized" error):
#    streamable_app = mcp.streamable_http_app()
#    streamable_app.router.lifespan_context = custom_lifespan  # Doesn't work!
#    uvicorn.run(streamable_app, host=host, port=port)
# 
# ✅ CORRECT APPROACH (used here):
#    await mcp.run_streamable_http_async()
# 
# REASONS:
# 1. streamable_http_app() creates its own internal lifespan that ignores
#    the FastMCP lifespan (mcp_lifespan), so database isn't initialized
# 2. Manually replacing router.lifespan_context doesn't work because Starlette
#    builds the middleware stack early, before our replacement takes effect
# 3. run_streamable_http_async() properly coordinates both:
#    - mcp_lifespan (for database management)
#    - Internal lifespan (for session_manager.run())
# 
# RESULT: Session manager task group is initialized before requests arrive,
#         and database is available for tools/resources.
# 
# See MCP_SERVER_ARCHITECTURE.md for detailed documentation.
# ==============================================================================

if __name__ == "__main__":
    import asyncio
    import logging
    
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)
    
    async def main():
        """Run the MCP server using FastMCP's async runner.
        
        This method properly handles the lifespan (mcp_lifespan) which manages
        the database, while FastMCP internally handles session_manager.run().
        The host and port are configured via FastMCP settings (host and port parameters).
        
        DO NOT change this to use streamable_http_app() + uvicorn.run() - it will
        cause session manager initialization issues. See architecture notes above.
        """
        logger.info(f"Starting MCP server using run_streamable_http_async()")
        logger.info(f"Host: {mcp_host}, Port: {mcp_port}")
        # This uses mcp_lifespan automatically and handles session_manager correctly
        await mcp.run_streamable_http_async()
    
    # Run the async function
    asyncio.run(main())

