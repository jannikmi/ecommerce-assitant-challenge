from pydantic import BaseModel, Field
from typing import Literal, Optional, List
from datetime import datetime

class CancelOrderInput(BaseModel):
    order_id: str

class CancelOrderResponse(BaseModel):
    """Response model for order cancellation operations."""
    status: Literal["success", "error"] = Field(
        ...,
        description="The status of the cancellation operation. 'success' if the order was cancelled, 'error' if cancellation failed."
    )
    message: str = Field(
        ...,
        description="A detailed message explaining the result of the cancellation attempt. Includes specific error reasons if cancellation failed."
    )
    error_code: Optional[Literal["order_not_found", "order_not_cancellable", "invalid_order_id"]] = Field(
        None,
        description="Structured error code for programmatic handling. Set when status is 'error'. Values: 'order_not_found' (order doesn't exist), 'order_not_cancellable' (order exists but can't be cancelled due to status/window), 'invalid_order_id' (order ID format is invalid)."
    )

class FindOrderByProductInput(BaseModel):
    user_id: str
    product_name: str

class GetOrderResourceInput(BaseModel):
    user_id: str
    order_id: str

class GetUserOrdersResourceInput(BaseModel):
    user_id: str

class GetOrderTrackingResourceInput(BaseModel):
    """Input model for order tracking resource validation."""
    user_id: str
    order_id: str

class OrderTracking(BaseModel):
    """Order tracking information including estimated delivery date and shipping status."""
    order_id: str = Field(..., description="The order ID in format ORD-XXXX")
    user_id: str = Field(..., description="The user ID that owns the order")
    estimated_delivery_date: datetime = Field(
        ...,
        description="The estimated delivery date calculated as order_date + expected_delivery_days"
    )
    shipping_status: Literal["pending", "in_transit", "delivered", "cancelled"] = Field(
        ...,
        description="The shipping status mapped from order status: pending→pending, shipped→in_transit, delivered→delivered, cancelled→cancelled"
    )
    order_date: datetime = Field(..., description="The original order date for reference")


class GetProductInfoInput(BaseModel):
    """Input model for product information retrieval."""
    product_query: str = Field(..., description="The user's product query or question")
    top_k: int = Field(default=3, ge=1, le=10, description="Number of top matching products to return")


class GetProductInfoResponse(BaseModel):
    """Response model for product information retrieval."""
    product_information: str = Field(
        ...,
        description="Concatenated content from matching product files"
    )
    matched_files: List[str] = Field(
        ...,
        description="List of filenames that matched (product IDs like PROD-A.txt)"
    )
    match_scores: List[int] = Field(
        ...,
        description="List of similarity scores in the same order as matched_files"
    )

