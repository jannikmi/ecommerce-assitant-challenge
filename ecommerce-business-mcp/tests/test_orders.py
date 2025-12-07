import pytest
from datetime import datetime, timedelta
from business_mcp.orders import is_order_cancellable, cancel_order, find_order_by_product, get_order_tracking
from shared.schemas.order import Order, ProductEntry
from pydantic import ValidationError
from business_mcp.mock_db import Database
from business_mcp.settings import BusinessSettings

@pytest.mark.parametrize(
    "order_id, order_date_offset_hours, status, expected_cancellable",
    [
        ("ORD-0001", 12, "pending", True),  # Within window, pending
        ("ORD-0002", 25, "pending", False), # Outside window, pending
        ("ORD-0003", 12, "cancelled", False),# Within window, already cancelled
        ("ORD-0004", 12, "shipped", False),  # Within window, already shipped
    ]
)
def test_is_order_cancellable(order_id, order_date_offset_hours, status, expected_cancellable):
    order_date = datetime.now() - timedelta(hours=order_date_offset_hours)
    order = Order(
        order_id=order_id,
        user_id="user1",
        products=[ProductEntry(product_id=f"P{order_id[-1]}", name=f"Product {order_id[-1]}", quantity=1, price=10.0)],
        order_date=order_date,
        status=status,
    )
    assert is_order_cancellable(order, datetime.now()) == expected_cancellable

@pytest.mark.parametrize(
    "order_id, expected_status, expected_message_part, final_order_status",
    [
        ("ORD-0001", "success", "cancelled", "cancelled"),  # Success path
        ("ORD-9999", "error", "not found", "pending"),       # Order not found
        ("ORD-0002", "error", "cannot be cancelled", "shipped"), # Already shipped
        ("ORD-0004", "error", "cannot be cancelled", "delivered"),# Outside cancellation window (delivered)
        ("ORD-0005", "error", "cannot be cancelled", "cancelled") # Already cancelled
    ]
)
def test_cancel_order_scenarios(setup_database: Database, order_id, expected_status, expected_message_part, final_order_status):
    result = cancel_order(setup_database, order_id)
    assert result.status == expected_status
    assert expected_message_part in result.message
    if expected_status == "success":
        assert setup_database.get_order(order_id).status == final_order_status
    elif setup_database.get_order(order_id):
        assert setup_database.get_order(order_id).status == final_order_status

@pytest.mark.parametrize(
    "order_id, should_be_valid",
    [
        ("ORD-1234", True),   # Valid format
        ("ORD-0001", True),   # Valid format with leading zeros
        ("ORD-9999", True),   # Valid format
        ("1234", False),      # Invalid: missing ORD- prefix
        ("INVALID", False),   # Invalid: no prefix, not digits
        ("ORD-", False),      # Invalid: no digits after prefix
        ("ORD-ABC", False),   # Invalid: non-numeric after prefix
        ("ord-1234", False),  # Invalid: lowercase prefix
    ]
)
def test_validate_order_id_format(order_id, should_be_valid):
    """Test order ID format validation via Pydantic Order model."""
    if should_be_valid:
        # Should create Order successfully
        order = Order(
            order_id=order_id,
            user_id="user1",
            products=[],
            order_date=datetime.now(),
            status="pending",
        )
        assert order.order_id == order_id
    else:
        # Should raise ValidationError
        with pytest.raises(ValidationError, match="Invalid order ID format"):
            Order(
                order_id=order_id,
                user_id="user1",
                products=[],
                order_date=datetime.now(),
                status="pending",
            )

@pytest.mark.parametrize(
    "user_id, product_name, expected_order_id",
    [
        ("user123", "wireless headfones", "ORD-0001"), # Fuzzy match
        ("user123", "usb-c charger", "ORD-0001"),    # Fuzzy match
        ("user123", "ergonomic keyboard", "ORD-0002"), # Exact match
        ("user123", "smart watch", "ORD-0004"),
        ("user123", "nonexistent product", None), # No match
        ("user456", "gaming mouse", "ORD-0003"),
    ]
)
def test_find_order_by_product(setup_database: Database, user_id, product_name, expected_order_id):
    order = find_order_by_product(setup_database, user_id, product_name)
    if expected_order_id:
        assert order.order_id == expected_order_id
    else:
        assert order is None

@pytest.mark.parametrize(
    "user_id, order_id, should_return_tracking, expected_shipping_status",
    [
        ("user123", "ORD-0001", True, "pending"),  # Pending order
        ("user123", "ORD-0002", True, "in_transit"),  # Shipped order
        ("user123", "ORD-0004", True, "delivered"),  # Delivered order
        ("user123", "ORD-0005", True, "cancelled"),  # Cancelled order
        ("user456", "ORD-0003", True, "pending"),  # Different user's order
        ("user123", "ORD-0003", False, None),  # Order exists but belongs to different user
        ("user123", "ORD-9999", False, None),  # Order does not exist
        ("user456", "ORD-0001", False, None),  # Order exists but belongs to different user
    ]
)
def test_get_order_tracking(setup_database: Database, user_id, order_id, should_return_tracking, expected_shipping_status):
    """Test the get_order_tracking business logic function."""
    tracking = get_order_tracking(setup_database, user_id, order_id)
    
    if should_return_tracking:
        assert tracking is not None
        assert tracking.order_id == order_id
        assert tracking.user_id == user_id
        assert tracking.shipping_status == expected_shipping_status
        
        # Verify estimated delivery date calculation
        order = setup_database.get_order(order_id)
        assert order is not None
        settings = BusinessSettings()
        expected_delivery = order.order_date + timedelta(days=settings.expected_delivery_days)
        # Allow small tolerance for datetime comparison
        assert abs((tracking.estimated_delivery_date - expected_delivery).total_seconds()) < 1
        
        # Verify order_date matches
        assert tracking.order_date == order.order_date
    else:
        assert tracking is None

@pytest.mark.parametrize(
    "order_status, expected_shipping_status",
    [
        ("pending", "pending"),
        ("shipped", "in_transit"),
        ("delivered", "delivered"),
        ("cancelled", "cancelled"),
    ]
)
def test_get_order_tracking_status_mapping(setup_database: Database, order_status, expected_shipping_status):
    """Test that order status is correctly mapped to shipping status."""
    # Create a test order with the specified status
    # Use a valid order ID format (ORD- followed by digits)
    test_order_id = "ORD-9999"
    test_order = Order(
        order_id=test_order_id,
        user_id="user123",
        products=[ProductEntry(product_id="PROD-TEST", name="Test Product", quantity=1, price=10.0)],
        order_date=datetime.now() - timedelta(hours=12),
        status=order_status,
    )
    # Manually add to database for testing
    setup_database.orders_db[test_order_id] = test_order
    
    tracking = get_order_tracking(setup_database, "user123", test_order_id)
    assert tracking is not None
    assert tracking.shipping_status == expected_shipping_status

def test_get_order_tracking_delivery_date_calculation(setup_database: Database):
    """Test that estimated delivery date is calculated correctly."""
    # Get an existing order
    order = setup_database.get_order("ORD-0001")
    assert order is not None
    
    tracking = get_order_tracking(setup_database, "user123", "ORD-0001")
    assert tracking is not None
    
    # Verify delivery date calculation
    settings = BusinessSettings()
    expected_delivery = order.order_date + timedelta(days=settings.expected_delivery_days)
    assert abs((tracking.estimated_delivery_date - expected_delivery).total_seconds()) < 1

