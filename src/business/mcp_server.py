from mcp.server.fastmcp import FastMCP, Context
from src.business import orders
from src.schemas.order import Order
from src.schemas.mcp_tools import CancelOrderInput, CancelOrderResponse, FindOrderByProductInput, GetOrderResourceInput, GetUserOrdersResourceInput
from src.business.mock_db import Database
from src.schemas.context import AppContext
from contextlib import asynccontextmanager
from typing import AsyncIterator, List, Optional

# Database instance managed by the lifespan context manager
_db: Database | None = None

@asynccontextmanager
async def app_lifespan(server: FastMCP) -> AsyncIterator[AppContext]:
    """Manage application lifecycle with type-safe context."""
    global _db
    _db = Database()
    await _db.connect()
    try:
        yield AppContext(db=_db)
    finally:
        await _db.disconnect()
        _db = None


mcp = FastMCP("EcommerceBusinessLogic", lifespan=app_lifespan, json_response=True)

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

if __name__ == "__main__":
    mcp.run()
