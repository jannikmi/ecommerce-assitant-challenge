---
name: Order Tracking MCP Resource
overview: Add Order Tracking functionality as an MCP resource that returns estimated delivery date (calculated dynamically from order_date + expected_delivery_days setting) and shipping status (mapped from order status).
todos:
  - id: add_delivery_setting
    content: Add expected_delivery_days setting to BusinessSettings in settings.py
    status: pending
  - id: create_tracking_schema
    content: Create OrderTracking Pydantic model and GetOrderTrackingResourceInput in schemas
    status: pending
  - id: add_business_logic
    content: Implement get_order_tracking function in orders.py with delivery date calculation and status mapping
    status: pending
    dependencies:
      - add_delivery_setting
      - create_tracking_schema
  - id: add_mcp_resource
    content: Add order-tracking MCP resource handler in server.py
    status: pending
    dependencies:
      - add_business_logic
  - id: add_integration_tests
    content: Add parametrized integration tests for order tracking resource in test_mcp_server.py
    status: pending
    dependencies:
      - add_mcp_resource
  - id: add_unit_tests
    content: Add unit tests for get_order_tracking business logic function
    status: pending
    dependencies:
      - add_business_logic
---

# Order Tracking MCP Resource Implementation

## Overview

Add Order Tracking as a new MCP resource that provides:
- **Estimated delivery date**: Calculated dynamically as `order_date + expected_delivery_days`
- **Shipping status**: Mapped from order status (pending→pending, shipped→in_transit, delivered→delivered, cancelled→cancelled)
- **Resource URI**: `order-tracking://{user_id}/{order_id}`

## Implementation Steps

### 1. Add Expected Delivery Days Setting

**File**: `[ecommerce-business-mcp/src/business_mcp/settings.py](ecommerce-business-mcp/src/business_mcp/settings.py)`

- Add `expected_delivery_days: int` field to `BusinessSettings` class
- Set default value (e.g., 5 days)
- Follow existing pattern with `cancellation_window_hours`

### 2. Create Order Tracking Schema

**File**: `[shared/schemas/mcp_tools.py](shared/schemas/mcp_tools.py)` or new file `[shared/schemas/order_tracking.py](shared/schemas/order_tracking.py)`

- Create `OrderTracking` Pydantic model with:
  - `order_id: str`
  - `user_id: str`
  - `estimated_delivery_date: datetime`
  - `shipping_status: Literal["pending", "in_transit", "delivered", "cancelled"]`
  - `order_date: datetime` (for reference)
- Create `GetOrderTrackingResourceInput` for validation (user_id, order_id)

### 3. Add Business Logic Function

**File**: `[ecommerce-business-mcp/src/business_mcp/orders.py](ecommerce-business-mcp/src/business_mcp/orders.py)`

- Add `get_order_tracking(db: Database, user_id: str, order_id: str) -> Optional[OrderTracking]` function
- Logic:
  - Retrieve order from database
  - Validate order belongs to user
  - Calculate estimated delivery date: `order.order_date + timedelta(days=settings.expected_delivery_days)`
  - Map order status to shipping status:
    - `"pending"` → `"pending"`
    - `"shipped"` → `"in_transit"`
    - `"delivered"` → `"delivered"`
    - `"cancelled"` → `"cancelled"`
  - Return `OrderTracking` model or `None` if order not found/doesn't belong to user
- Add docstring following Google style

### 4. Add MCP Resource Handler

**File**: `[ecommerce-business-mcp/src/business_mcp/server.py](ecommerce-business-mcp/src/business_mcp/server.py)`

- Add `@mcp.resource("order-tracking://{user_id}/{order_id}")` decorator
- Create `get_order_tracking_resource(user_id: str, order_id: str) -> OrderTracking | None` function
- Validate input using `GetOrderTrackingResourceInput` Pydantic model
- Call business logic function from `orders.py`
- Follow existing resource pattern (similar to `get_order_resource`)
- Add comprehensive docstring

### 5. Add Tests

**File**: `[ecommerce-business-mcp/tests/test_mcp_server.py](ecommerce-business-mcp/tests/test_mcp_server.py)`

- Add parametrized test `test_get_order_tracking_resource`:
  - Test cases:
    - Valid order with different statuses (pending, shipped, delivered, cancelled)
    - Order not found
    - Order belongs to different user
    - Verify estimated_delivery_date calculation
    - Verify shipping_status mapping
- Use `@pytest.mark.parametrize` for systematic testing
- Follow existing test patterns with `client_session` fixture

**File**: `[ecommerce-business-mcp/tests/test_orders.py](ecommerce-business-mcp/tests/test_orders.py)` (if exists)

- Add unit tests for `get_order_tracking` business logic function
- Test edge cases: None order, wrong user, status mapping

## Design Decisions

- **Shipping Status Mapping**: Direct mapping from order status ensures consistency and simplicity
- **Estimated Delivery Date**: Always calculated (even for delivered/cancelled orders) for consistency, though it may not be meaningful for those statuses
- **Resource Pattern**: Follows existing `orders://{user_id}/{order_id}` pattern for consistency
- **Settings Location**: Added to `BusinessSettings` alongside `cancellation_window_hours` for centralized business configuration

## Files to Modify

1. `ecommerce-business-mcp/src/business_mcp/settings.py` - Add setting
2. `shared/schemas/mcp_tools.py` or new file - Add schema
3. `ecommerce-business-mcp/src/business_mcp/orders.py` - Add business logic
4. `ecommerce-business-mcp/src/business_mcp/server.py` - Add resource handler
5. `ecommerce-business-mcp/tests/test_mcp_server.py` - Add integration tests
6. `ecommerce-business-mcp/tests/test_orders.py` - Add unit tests (if file exists)

## Testing Strategy

- **Integration Tests**: Test resource via MCP client session (like existing resource tests)
- **Unit Tests**: Test business logic function directly with mock database
- **Edge Cases**: None values, wrong user, all status mappings, delivery date calculation
- **Parametrized Tests**: Use `@pytest.mark.parametrize` for comprehensive coverage