from shared.schemas.order import Order
from shared.schemas.mcp_tools import CancelOrderResponse, OrderTracking
from shared.schemas.constants import OrderStatus
from business_mcp.mock_db import Database
from business_mcp.settings import BusinessSettings
from datetime import datetime, timedelta
from typing import Optional
from thefuzz import fuzz

# Fuzzy matching threshold for product name matching (0-100 scale)
FUZZY_MATCH_THRESHOLD: int = 80


def is_order_cancellable(order: Order, current_time: datetime) -> bool:
    """
    Checks if an order is cancellable based on business rules.
    An order can be cancelled if:
    1. Its status is 'pending'.
    2. It was placed within the cancellation window (e.g., 24 hours).
    
    Args:
        order: Order to check
        current_time: Current datetime for comparison
        
    Returns:
        True if order can be cancelled, False otherwise
    """
    if order.status != OrderStatus.PENDING:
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
        if order.status != OrderStatus.PENDING:
            reasons.append(f"the order status is '{order.status}' and only '{OrderStatus.PENDING}' orders can be cancelled")
        
        if time_since_order > timedelta(hours=cancellation_window_hours):
            reasons.append(f"the order was placed {hours_since_order:.1f} hours ago, but orders can only be cancelled within {cancellation_window_hours} hours of placement")
        
        reason_text = " and ".join(reasons) if len(reasons) > 1 else reasons[0] if reasons else "it does not meet the cancellation criteria"
        return CancelOrderResponse(
            status="error",
            message=f"Order {order_id} cannot be cancelled because {reason_text}.",
            error_code="order_not_cancellable"
        )

    db.update_order_status(order_id, OrderStatus.CANCELLED)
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
            if fuzz.ratio(product_name.lower(), product_entry.name.lower()) > FUZZY_MATCH_THRESHOLD:
                matching_orders.append(order)
                break  # Only add each order once, even if multiple products match
    
    if not matching_orders:
        return None
    
    # Return the latest order (most recent order_date)
    return max(matching_orders, key=lambda o: o.order_date)

def get_order_tracking(db: Database, user_id: str, order_id: str) -> Optional[OrderTracking]:
    """
    Retrieves order tracking information for a given order.
    
    This function:
    - Validates that the order exists and belongs to the specified user
    - Calculates the estimated delivery date as order_date + expected_delivery_days
    - Maps the order status to shipping status:
      * "pending" → "pending"
      * "shipped" → "in_transit"
      * "delivered" → "delivered"
      * "cancelled" → "cancelled"
    
    Args:
        db: The database instance to query orders from.
        user_id: The user ID that owns the order.
        order_id: The order ID (must be in format ORD-XXXX).
    
    Returns:
        OrderTracking model with estimated delivery date and shipping status if order is found
        and belongs to the user, None otherwise.
    """
    order = db.get_order(order_id)
    if not order:
        return None
    
    # Validate that the order belongs to the user
    if order.user_id != user_id:
        return None
    
    # Get settings for expected delivery days
    settings = BusinessSettings()
    
    # Calculate estimated delivery date
    estimated_delivery_date = order.order_date + timedelta(days=settings.expected_delivery_days)
    
    # Map order status to shipping status
    status_mapping = {
        OrderStatus.PENDING: "pending",
        OrderStatus.SHIPPED: "in_transit",
        OrderStatus.DELIVERED: "delivered",
        OrderStatus.CANCELLED: "cancelled",
    }
    shipping_status = status_mapping.get(order.status, "pending")
    
    return OrderTracking(
        order_id=order.order_id,
        user_id=order.user_id,
        estimated_delivery_date=estimated_delivery_date,
        shipping_status=shipping_status,
        order_date=order.order_date,
    )

