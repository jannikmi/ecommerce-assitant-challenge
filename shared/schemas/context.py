from dataclasses import dataclass
from typing import Any

@dataclass
class AppContext:
    """Application context with typed dependencies."""
    db: Any  # Database instance - actual type imported in business-mcp component

