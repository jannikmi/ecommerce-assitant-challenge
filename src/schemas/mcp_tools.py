from pydantic import BaseModel

class CancelOrderInput(BaseModel):
    order_id: str

class GetOrderResourceInput(BaseModel):
    user_id: str
    order_id: str

class GetUserOrdersResourceInput(BaseModel):
    user_id: str
