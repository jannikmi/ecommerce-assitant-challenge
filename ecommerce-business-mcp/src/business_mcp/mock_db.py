from typing import Dict, Optional, List
from shared.schemas.order import Order, ProductEntry
from datetime import datetime, timedelta
import copy

class Database:
    def __init__(self):
        self.orders_db: Dict[str, Order] = {}
        self.seed_db()

    async def connect(self) -> "Database":
        return self

    async def disconnect(self) -> None:
        self.orders_db.clear()

    def get_order(self, order_id: str) -> Optional[Order]:
        return self.orders_db.get(order_id)

    def update_order_status(self, order_id: str, status: str) -> Optional[Order]:
        order = self.orders_db.get(order_id)
        if order:
            order_copy = copy.deepcopy(order) # Create a copy to avoid modifying the original in-place during iteration
            order_copy.status = status
            self.orders_db[order_id] = order_copy
            return order_copy
        return None

    def get_orders_by_user(self, user_id: str) -> List[Order]:
        return [copy.deepcopy(order) for order in self.orders_db.values() if order.user_id == user_id]

    def seed_db(self):
        self.orders_db["ORD-0001"] = Order(
            order_id="ORD-0001",
            user_id="user123",
            products=[
                ProductEntry(product_id="PROD-A", name="Wireless Headphones", quantity=1, price=99.99),
                ProductEntry(product_id="PROD-B", name="USB-C Charger", quantity=2, price=15.00),
            ],
            order_date=datetime.now() - timedelta(hours=12),
            status="pending",
        )
        self.orders_db["ORD-0002"] = Order(
            order_id="ORD-0002",
            user_id="user123",
            products=[
                ProductEntry(product_id="PROD-C", name="Ergonomic Keyboard", quantity=1, price=75.00),
            ],
            order_date=datetime.now() - timedelta(days=2),
            status="shipped",
        )
        self.orders_db["ORD-0003"] = Order(
            order_id="ORD-0003",
            user_id="user456",
            products=[
                ProductEntry(product_id="PROD-D", name="Gaming Mouse", quantity=1, price=50.00),
            ],
            order_date=datetime.now() - timedelta(hours=3),
            status="pending",
        )
        self.orders_db["ORD-0004"] = Order(
            order_id="ORD-0004",
            user_id="user123",
            products=[
                ProductEntry(product_id="PROD-E", name="Smart Watch", quantity=1, price=199.99),
            ],
            order_date=datetime.now() - timedelta(hours=30),
            status="delivered",
        )
        self.orders_db["ORD-0005"] = Order(
            order_id="ORD-0005",
            user_id="user123",
            products=[
                ProductEntry(product_id="PROD-F", name="Laptop Stand", quantity=1, price=30.00),
            ],
            order_date=datetime.now() - timedelta(hours=5),
            status="cancelled",
        )

