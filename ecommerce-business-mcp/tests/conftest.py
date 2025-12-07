import sys
from pathlib import Path

# Add project root to path BEFORE any other imports so 'shared' module can be found
project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import pytest
from business_mcp.mock_db import Database

@pytest.fixture(autouse=True)
def setup_database():
    db = Database()
    db.seed_db()
    yield db
    db.orders_db.clear()

