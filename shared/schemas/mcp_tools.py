from pydantic import BaseModel, Field
from typing import Literal, Optional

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

