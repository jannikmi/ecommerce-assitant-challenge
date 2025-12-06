"""Exceptions for the Agent framework."""

class AgentBaseError(Exception):
    """Base exception for all agent-related errors."""
    pass

class SchemaError(AgentBaseError):
    """Raised when there is a schema validation error."""
    pass

class ToolError(AgentBaseError):
    """Raised when there is an error executing a tool."""
    pass

class LLMError(AgentBaseError):
    """Raised when there is an error interacting with the LLM."""
    pass

