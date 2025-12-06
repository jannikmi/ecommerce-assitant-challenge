import pytest
from src.business.mock_db import Database

@pytest.fixture(autouse=True)
def setup_database():
    db = Database()
    db.seed_db()
    yield db
    db.orders_db.clear()
