from datetime import datetime
from typing import List, Optional, ClassVar
from pydantic import BaseModel, Field, ValidationError, field_validator

from shared.schemas.constants import ORDER_ID_PREFIX, OrderStatus

class ProductEntry(BaseModel):
    product_id: str
    name: str
    quantity: int
    price: float

class Order(BaseModel):
    order_id: str
    user_id: str
    products: List[ProductEntry]
    order_date: datetime
    status: str = Field(default=OrderStatus.PENDING)

    @field_validator('order_id')
    @classmethod
    def validate_order_id_format(cls, v: str) -> str:
        """Validates that order ID follows the format ORD-XXXX where XXXX are digits.
        
        Args:
            v: Order ID string to validate
            
        Returns:
            Validated order ID string
            
        Raises:
            ValueError: If order ID format is invalid
        """
        if not (v.startswith(ORDER_ID_PREFIX) and v[len(ORDER_ID_PREFIX):].isdigit()):
            raise ValueError(f"Invalid order ID format: Must start with '{ORDER_ID_PREFIX}' followed by digits")
        return v

