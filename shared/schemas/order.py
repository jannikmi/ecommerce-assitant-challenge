from datetime import datetime
from typing import List, Optional, ClassVar
from pydantic import BaseModel, Field, ValidationError, field_validator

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
    status: str = Field(default="pending")

    @field_validator('order_id')
    @classmethod
    def validate_order_id_format(cls, v: str) -> str:
        if not (v.startswith("ORD-") and v[4:].isdigit()):
            raise ValueError("Invalid order ID format: Must start with 'ORD-' followed by digits")
        return v

