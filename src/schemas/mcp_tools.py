from pydantic import BaseModel, Field
from typing import Literal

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

class FindOrderByProductInput(BaseModel):
    user_id: str
    product_name: str

class GetOrderResourceInput(BaseModel):
    user_id: str
    order_id: str

class GetUserOrdersResourceInput(BaseModel):
    user_id: str
