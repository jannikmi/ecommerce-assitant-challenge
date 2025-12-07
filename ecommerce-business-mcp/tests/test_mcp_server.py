import pytest
import pytest_asyncio
import json
from mcp.client.session import ClientSession
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import TextContent
from business_mcp.server import mcp
from business_mcp.mock_db import Database
from shared.schemas.order import Order, ProductEntry
from datetime import datetime, timedelta


def _create_test_order(order_id, user_id, product_id, product_name, quantity, price, 
                      hours_ago, status):
    """Helper function to create test orders."""
    return Order(
        order_id=order_id,
        user_id=user_id,
        products=[ProductEntry(product_id=product_id, name=product_name, quantity=quantity, price=price)],
        order_date=datetime.now() - timedelta(hours=hours_ago),
        status=status,
    )


@pytest_asyncio.fixture(scope="function")
async def client_session():
    """Create an MCP client session connected to the server via in-memory transport.
    
    Note: Using pytest_asyncio.fixture to ensure proper async handling and cleanup.
    Using function scope to ensure each test gets a fresh session.
    
    The teardown may show RuntimeError about cancel scope, but this is a known issue
    with pytest-asyncio and anyio task groups that doesn't affect test correctness.
    """
    # Create connected server and client session using in-memory transport
    # FastMCP (from mcp.server.fastmcp, part of official MCP Python SDK) instance can be
    # passed directly to create_connected_server_and_client_session
    # The database will be seeded automatically by Database.__init__() via seed_db()
    try:
        async with create_connected_server_and_client_session(mcp) as session:
            # Initialize server by calling list_tools to ensure server is ready
            await session.list_tools()
            yield session
            # The context manager will handle cleanup when exiting this block
    except RuntimeError as e:
        # Suppress known teardown error with anyio task groups and pytest-asyncio
        # This is a known issue that doesn't affect test correctness
        if "cancel scope" in str(e).lower() or "different task" in str(e).lower():
            # Test passed, just teardown issue - ignore it
            pass
        else:
            raise


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "order_id, expected_status, expected_message_part, should_update_status",
    [
        ("ORD-0001", "success", "cancelled", True),  # Cancellable order (pending, 12h ago)
        ("ORD-9999", "error", "not found", False),  # Order not found
        ("ORD-0002", "error", "cannot be cancelled", False),  # Already shipped
        ("ORD-0004", "error", "cannot be cancelled", False),  # Already delivered
        ("ORD-0005", "error", "cannot be cancelled", False),  # Already cancelled
    ]
)
async def test_cancel_order_tool(client_session: ClientSession, order_id, expected_status, 
                                 expected_message_part, should_update_status):
    """Test the cancel_order tool via MCP client."""
    # Call the tool through MCP client
            # FastMCP (official SDK) with json_response=True - the function signature is: cancel_order(input: CancelOrderInput)
    # The parameter is named "input", so we pass {"input": {"order_id": order_id}}
    result = await client_session.call_tool("cancel_order", {"input": {"order_id": order_id}})
    
    # Verify response structure
    assert len(result.content) > 0
    assert isinstance(result.content[0], TextContent)
    
    # Parse JSON response (may contain newlines)
    response_text = result.content[0].text.strip()
    assert response_text, f"Response text is empty. Full result: {result}"
    response_data = json.loads(response_text)
    assert response_data["status"] == expected_status
    assert expected_message_part in response_data["message"].lower()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "user_id, order_id, should_return_order, expected_fields",
    [
        ("user123", "ORD-0001", True, ["order_id", "user_id", "products", "order_date", "status"]),
        ("user123", "ORD-0002", True, ["order_id", "user_id", "products", "order_date", "status"]),
        ("user456", "ORD-0003", True, ["order_id", "user_id", "products", "order_date", "status"]),
        ("user123", "ORD-0003", False, None),  # Order exists but belongs to different user
        ("user123", "ORD-9999", False, None),  # Order does not exist
        ("user456", "ORD-0001", False, None),  # Order exists but belongs to different user
    ]
)
async def test_get_order_resource(client_session: ClientSession, user_id, order_id, 
                                  should_return_order, expected_fields):
    """Test the get_order_resource via MCP client."""
    # Read resource through MCP client
    uri = f"orders://{user_id}/{order_id}"
    result = await client_session.read_resource(uri)
    
    if should_return_order:
        # Should return the order as JSON (serialized Pydantic model)
        assert len(result.contents) > 0
        assert result.contents[0].text is not None
        assert result.contents[0].text != ""
        assert result.contents[0].text != "null"
        
        # Parse and validate JSON
        order_dict = json.loads(result.contents[0].text)
        assert order_dict["order_id"] == order_id
        assert order_dict["user_id"] == user_id
        
        # Validate all expected fields are present
        if expected_fields:
            assert all(field in order_dict for field in expected_fields)
    else:
        # Should return null (None serialized as JSON) or empty content
        if result.contents:
            # FastMCP (official SDK) serializes None as "null" in JSON
            assert result.contents[0].text == "null" or result.contents[0].text == ""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "user_id, expected_order_count, expected_order_ids, should_validate_structure",
    [
        ("user123", 4, ["ORD-0001", "ORD-0002", "ORD-0004", "ORD-0005"], True),  # User with multiple orders
        ("user456", 1, ["ORD-0003"], True),  # User with one order
        ("user999", 0, [], False),  # User with no orders
    ]
)
async def test_get_user_orders_resource(client_session: ClientSession, user_id, expected_order_count, 
                                        expected_order_ids, should_validate_structure):
    """Test the get_user_orders_resource via MCP client."""
    # Read resource through MCP client
    uri = f"orders://{user_id}"
    result = await client_session.read_resource(uri)
    
    # Should always return content (even if empty list)
    assert len(result.contents) > 0
    assert result.contents[0].text is not None
    
    # Parse JSON array
    orders_list = json.loads(result.contents[0].text)
    assert isinstance(orders_list, list)
    assert len(orders_list) == expected_order_count
    assert all(order["user_id"] == user_id for order in orders_list)
    
    if should_validate_structure and expected_order_count > 0:
        result_order_ids = [order["order_id"] for order in orders_list]
        assert set(result_order_ids) == set(expected_order_ids)
        # Validate JSON structure
        assert all(isinstance(order, dict) for order in orders_list)
        assert all("order_id" in order for order in orders_list)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "user_id, order_id, should_return_tracking, expected_shipping_status, expected_fields",
    [
        ("user123", "ORD-0001", True, "pending", ["order_id", "user_id", "estimated_delivery_date", "shipping_status", "order_date"]),  # Pending order
        ("user123", "ORD-0002", True, "in_transit", ["order_id", "user_id", "estimated_delivery_date", "shipping_status", "order_date"]),  # Shipped order
        ("user123", "ORD-0004", True, "delivered", ["order_id", "user_id", "estimated_delivery_date", "shipping_status", "order_date"]),  # Delivered order
        ("user123", "ORD-0005", True, "cancelled", ["order_id", "user_id", "estimated_delivery_date", "shipping_status", "order_date"]),  # Cancelled order
        ("user456", "ORD-0003", True, "pending", ["order_id", "user_id", "estimated_delivery_date", "shipping_status", "order_date"]),  # Different user's order
        ("user123", "ORD-0003", False, None, None),  # Order exists but belongs to different user
        ("user123", "ORD-9999", False, None, None),  # Order does not exist
        ("user456", "ORD-0001", False, None, None),  # Order exists but belongs to different user
    ]
)
async def test_get_order_tracking_resource(client_session: ClientSession, user_id, order_id, 
                                          should_return_tracking, expected_shipping_status, expected_fields):
    """Test the get_order_tracking_resource via MCP client."""
    from datetime import datetime, timedelta
    from business_mcp.settings import BusinessSettings
    
    # Read resource through MCP client
    uri = f"order-tracking://{user_id}/{order_id}"
    result = await client_session.read_resource(uri)
    
    if should_return_tracking:
        # Should return the tracking info as JSON (serialized Pydantic model)
        assert len(result.contents) > 0
        assert result.contents[0].text is not None
        assert result.contents[0].text != ""
        assert result.contents[0].text != "null"
        
        # Parse and validate JSON
        tracking_dict = json.loads(result.contents[0].text)
        assert tracking_dict["order_id"] == order_id
        assert tracking_dict["user_id"] == user_id
        assert tracking_dict["shipping_status"] == expected_shipping_status
        
        # Validate all expected fields are present
        if expected_fields:
            assert all(field in tracking_dict for field in expected_fields)
        
        # Verify estimated_delivery_date is a valid datetime string and is calculated correctly
        estimated_delivery_str = tracking_dict["estimated_delivery_date"]
        estimated_delivery = datetime.fromisoformat(estimated_delivery_str.replace("Z", "+00:00") if estimated_delivery_str.endswith("Z") else estimated_delivery_str)
        order_date_str = tracking_dict["order_date"]
        order_date = datetime.fromisoformat(order_date_str.replace("Z", "+00:00") if order_date_str.endswith("Z") else order_date_str)
        
        # Verify estimated delivery date is order_date + expected_delivery_days
        settings = BusinessSettings()
        expected_delivery = order_date + timedelta(days=settings.expected_delivery_days)
        # Allow small tolerance for datetime parsing/rounding
        assert abs((estimated_delivery - expected_delivery).total_seconds()) < 60
    else:
        # Should return null (None serialized as JSON) or empty content
        if result.contents:
            # FastMCP (official SDK) serializes None as "null" in JSON
            assert result.contents[0].text == "null" or result.contents[0].text == ""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "product_query, top_k, expected_min_matches, expected_filename, expected_keywords",
    [
        ("wireless headphones", 3, 1, "PROD-A.txt", ["Wireless Headphones", "PROD-A", "99.99"]),
        ("headphones", 3, 1, "PROD-A.txt", ["Wireless Headphones", "Bluetooth"]),
        ("wireless headfones", 3, 1, "PROD-A.txt", ["Wireless Headphones"]),  # Fuzzy match with typo
        ("usb charger", 3, 1, "PROD-B.txt", ["USB-C Charger", "PROD-B", "15.00"]),
        ("usb-c charger", 3, 1, "PROD-B.txt", ["USB-C Charger", "Power Delivery"]),
        ("keyboard", 3, 1, "PROD-C.txt", ["Ergonomic Keyboard", "PROD-C", "75.00"]),
        ("ergonomic", 3, 1, "PROD-C.txt", ["Ergonomic Keyboard"]),
        ("gaming mouse", 3, 1, "PROD-D.txt", ["Gaming Mouse", "PROD-D", "50.00"]),
        ("smart watch", 3, 1, "PROD-E.txt", ["Smart Watch", "PROD-E", "199.99"]),
        ("laptop stand", 3, 1, "PROD-F.txt", ["Laptop Stand", "PROD-F", "30.00"]),
        # Note: Single words like "mouse", "watch", "stand" may not match well
        # with fuzzy matching threshold of 60% as they compare against full product names
    ],
)
async def test_get_product_info_tool(client_session: ClientSession, product_query, top_k,
                                     expected_min_matches, expected_filename, expected_keywords):
    """Test the get_product_info tool via MCP client."""
    # Call the tool through MCP client
    # FastMCP (official SDK) with json_response=True - the function signature is: get_product_info(input: GetProductInfoInput)
    # The parameter is named "input", so we pass {"input": {"product_query": product_query, "top_k": top_k}}
    result = await client_session.call_tool("get_product_info", {
        "input": {
            "product_query": product_query,
            "top_k": top_k
        }
    })
    
    # Verify response structure
    assert len(result.content) > 0
    assert isinstance(result.content[0], TextContent)
    
    # Parse JSON response
    response_text = result.content[0].text.strip()
    assert response_text, f"Response text is empty. Full result: {result}"
    response_data = json.loads(response_text)
    
    # Verify response structure
    assert "product_information" in response_data
    assert "matched_files" in response_data
    assert "match_scores" in response_data
    
    # Verify we got at least the expected number of matches
    assert len(response_data["matched_files"]) >= expected_min_matches
    
    # Verify expected filename is in the matches
    assert expected_filename in response_data["matched_files"]
    
    # Verify product information contains expected keywords
    product_info_lower = response_data["product_information"].lower()
    for keyword in expected_keywords:
        assert keyword.lower() in product_info_lower, f"Expected keyword '{keyword}' not found in product info"
    
    # Verify match_scores has same length as matched_files
    assert len(response_data["match_scores"]) == len(response_data["matched_files"])
    
    # Verify scores are in descending order
    if len(response_data["match_scores"]) > 1:
        scores = response_data["match_scores"]
        assert scores == sorted(scores, reverse=True), "Scores should be in descending order"
    
    # Verify all scores are non-negative and reasonable (0-100)
    for score in response_data["match_scores"]:
        assert 0 <= score <= 100, f"Score {score} should be between 0 and 100"


@pytest.mark.asyncio
async def test_get_product_info_tool_no_matches(client_session: ClientSession):
    """Test the get_product_info tool with a query that has no matches."""
    result = await client_session.call_tool("get_product_info", {
        "input": {
            "product_query": "nonexistent product xyz 12345",
            "top_k": 3
        }
    })
    
    # Verify response structure
    assert len(result.content) > 0
    response_text = result.content[0].text.strip()
    response_data = json.loads(response_text)
    
    # Should return empty results
    assert response_data["product_information"] == ""
    assert response_data["matched_files"] == []
    assert response_data["match_scores"] == []


@pytest.mark.asyncio
async def test_get_product_info_tool_top_k_limit(client_session: ClientSession):
    """Test that top_k parameter limits the number of results."""
    result = await client_session.call_tool("get_product_info", {
        "input": {
            "product_query": "device",
            "top_k": 2
        }
    })
    
    # Verify response structure
    assert len(result.content) > 0
    response_text = result.content[0].text.strip()
    response_data = json.loads(response_text)
    
    # Should not exceed top_k
    assert len(response_data["matched_files"]) <= 2
    assert len(response_data["match_scores"]) <= 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "product_query",
    [
        "wireless headphones",
        "usb-c charger",
        "ergonomic keyboard",
        "gaming mouse",
        "smart watch",
        "laptop stand",
    ],
)
async def test_get_product_info_tool_all_products(client_session: ClientSession, product_query):
    """Test that all expected products can be retrieved via the tool."""
    result = await client_session.call_tool("get_product_info", {
        "input": {
            "product_query": product_query,
            "top_k": 1
        }
    })
    
    # Verify response structure
    assert len(result.content) > 0
    response_text = result.content[0].text.strip()
    response_data = json.loads(response_text)
    
    # Should find at least one match
    assert len(response_data["matched_files"]) >= 1
    assert len(response_data["product_information"]) > 0
    
    # Verify product information format includes separators
    assert "--- Product:" in response_data["product_information"] or "PROD-" in response_data["product_information"]

