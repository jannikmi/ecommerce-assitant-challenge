import logging
import time
import uuid
from contextlib import contextmanager
from typing import Any, Dict, Optional

logger = logging.getLogger("agent_framework")

class AgentLogger:
    """Structured logging for the agent framework."""
    
    @staticmethod
    def log_event(event_type: str, details: Dict[str, Any], session_id: Optional[str] = None):
        """Logs a structured event."""
        log_data = {
            "event": event_type,
            "timestamp": time.time(),
            "details": details
        }
        if session_id:
            log_data["session_id"] = session_id
            
        logger.info(f"Agent Event: {event_type}", extra={"structured_data": log_data})

    @staticmethod
    def log_error(error_type: str, message: str, session_id: Optional[str] = None):
        """Logs an error."""
        logger.error(f"{error_type}: {message}", extra={"session_id": session_id})

@contextmanager
def trace_execution(operation_name: str, session_id: Optional[str] = None):
    """Context manager to trace execution time of an operation."""
    trace_id = str(uuid.uuid4())
    start_time = time.time()
    AgentLogger.log_event(f"{operation_name}_started", {"trace_id": trace_id}, session_id)
    try:
        yield trace_id
    finally:
        duration = time.time() - start_time
        AgentLogger.log_event(f"{operation_name}_completed", {"trace_id": trace_id, "duration": duration}, session_id)

