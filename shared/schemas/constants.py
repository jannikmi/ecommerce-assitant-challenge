"""Constants used across the e-commerce assistant system.

This module defines shared constants to avoid magic strings and improve maintainability.
"""

from typing import Final

# Order ID format
ORDER_ID_PREFIX: Final[str] = "ORD-"

# Order status values
class OrderStatus:
    """Order status constants."""
    PENDING: Final[str] = "pending"
    CANCELLED: Final[str] = "cancelled"
    SHIPPED: Final[str] = "shipped"
    DELIVERED: Final[str] = "delivered"
    ACTIVE: Final[str] = "active"  # Legacy status, maps to pending

# Agent names
class AgentName:
    """Agent name constants."""
    ORCHESTRATOR: Final[str] = "OrchestratorAgent"
    ORDER_IDENTIFICATION: Final[str] = "OrderIdentificationAgent"
    ORDER_CANCELLATION: Final[str] = "OrderCancellationAgent"

