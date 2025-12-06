from mcp.server.fastmcp import FastMCP, Context
from src.business import orders
from src.schemas.order import Order
from src.schemas.mcp_tools import CancelOrderInput, GetOrderResourceInput, GetUserOrdersResourceInput
from src.business.mock_db import Database
from src.schemas.context import AppContext
from contextlib import asynccontextmanager
from typing import AsyncIterator, List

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
def cancel_order(input: CancelOrderInput) -> dict:
    """
    Cancels an order given its ID.
    :param input: A Pydantic model containing the order ID.
    :return: A dictionary indicating the status of the cancellation.
    """
    # Access database from lifespan context
    db: Database = _get_db()
    return orders.cancel_order(db, input.order_id)

@mcp.resource("orders://{user_id}/{order_id}")
def get_order_resource(user_id: str, order_id: str) -> Order | None:
    """
    Retrieves a specific order for a user.
    :param user_id: The user ID.
    :param order_id: The order ID.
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
    :param user_id: The user ID.
    :return: A list of Order Pydantic models.
    """
    # Validate and type-check using Pydantic schema
    input_data = GetUserOrdersResourceInput(user_id=user_id)
    
    # Access database from lifespan context
    db: Database = _get_db()
    user_orders = db.get_orders_by_user(input_data.user_id)
    return user_orders

if __name__ == "__main__":
    mcp.run()
