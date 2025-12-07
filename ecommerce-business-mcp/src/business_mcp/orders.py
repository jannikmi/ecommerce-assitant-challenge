from shared.schemas.order import Order
from shared.schemas.mcp_tools import CancelOrderResponse
from business_mcp.mock_db import Database
from business_mcp.settings import BusinessSettings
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

def cancel_order(db: Database, order_id: str) -> CancelOrderResponse:
    """
    Attempts to cancel an order. Returns a CancelOrderResponse with status and message.
    This function performs all validation and business rule checks deterministically.
    """
    # Order ID format is validated by the Pydantic Order schema on creation

    order = db.get_order(order_id)
    if not order:
        return CancelOrderResponse(
            status="error",
            message=f"Order with ID {order_id} not found.",
            error_code="order_not_found"
        )

    current_time = datetime.now()
    if not is_order_cancellable(order, current_time):
        # Build verbose error message with all relevant information
        settings = BusinessSettings()
        cancellation_window_hours = settings.cancellation_window_hours
        time_since_order = current_time - order.order_date
        hours_since_order = time_since_order.total_seconds() / 3600
        
        reasons = []
        if order.status != "pending":
            reasons.append(f"the order status is '{order.status}' and only 'pending' orders can be cancelled")
        
        if time_since_order > timedelta(hours=cancellation_window_hours):
            reasons.append(f"the order was placed {hours_since_order:.1f} hours ago, but orders can only be cancelled within {cancellation_window_hours} hours of placement")
        
        reason_text = " and ".join(reasons) if len(reasons) > 1 else reasons[0] if reasons else "it does not meet the cancellation criteria"
        return CancelOrderResponse(
            status="error",
            message=f"Order {order_id} cannot be cancelled because {reason_text}.",
            error_code="order_not_cancellable"
        )

    db.update_order_status(order_id, "cancelled")
    return CancelOrderResponse(
        status="success",
        message=f"Order {order_id} has been cancelled."
    )

def find_order_by_product(db: Database, user_id: str, product_name: str) -> Optional[Order]:
    """
    Finds an order for a given user that contains a product with a name that fuzzily matches product_name.
    
    If multiple orders contain the same or similar product, returns the latest order (by order_date).
    """
    user_orders = db.get_orders_by_user(user_id)
    matching_orders = []
    
    for order in user_orders:
        for product_entry in order.products:
            if fuzz.ratio(product_name.lower(), product_entry.name.lower()) > 80: # Fuzzy match threshold
                matching_orders.append(order)
                break  # Only add each order once, even if multiple products match
    
    if not matching_orders:
        return None
    
    # Return the latest order (most recent order_date)
    return max(matching_orders, key=lambda o: o.order_date)

