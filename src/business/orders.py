from src.schemas.order import Order
from src.business.mock_db import Database
from src.settings.business import BusinessSettings
from datetime import datetime, timedelta
from typing import Optional
from thefuzz import fuzz


def is_order_cancellable(order: Order, current_time: datetime) -> bool:
    """
    Checks if an order is cancellable based on business rules.
    An order can be cancelled if:
    1. Its status is 'pending'.
    2. It was placed within the cancellation window (e.g., 24 hours).
    """
    if order.status != "pending":
        return False

    settings = BusinessSettings()
    cancellation_window = timedelta(hours=settings.cancellation_window_hours)
    return (current_time - order.order_date) <= cancellation_window

def cancel_order(db: Database, order_id: str) -> dict:
    """
    Attempts to cancel an order. Returns a dictionary with status and message.
    """
    # Order ID format is validated by the Pydantic Order schema on creation

    order = db.get_order(order_id)
    if not order:
        return {"status": "error", "message": f"Order with ID {order_id} not found."}

    if not is_order_cancellable(order, datetime.now()):
        return {"status": "error", "message": f"Order {order_id} cannot be cancelled at this time."}

    db.update_order_status(order_id, "cancelled")
    return {"status": "success", "message": f"Order {order_id} has been cancelled."}

def find_order_by_product(db: Database, user_id: str, product_name: str) -> Optional[Order]:
    """
    Finds an order for a given user that contains a product with a name that fuzzily matches product_name.
    """
    user_orders = db.get_orders_by_user(user_id)
    for order in user_orders:
        for product_entry in order.products:
            if fuzz.ratio(product_name.lower(), product_entry.name.lower()) > 80: # Fuzzy match threshold
                return order
    return None
