from dataclasses import dataclass
from src.business.mock_db import Database

@dataclass
class AppContext:
    """Application context with typed dependencies."""
    db: Database
