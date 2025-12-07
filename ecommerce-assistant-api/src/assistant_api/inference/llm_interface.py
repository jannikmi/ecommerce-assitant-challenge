"""Abstract base class for LLM providers."""

from abc import ABC, abstractmethod
from typing import Any, List, Dict, Optional
from dataclasses import dataclass
from pydantic import BaseModel


@dataclass
class LLMResponse:
    """Standard response from LLM."""
    content: str | None = None
    tool_calls: List[Dict[str, Any]] | None = None
    parsed: BaseModel | None = None


class LLMInterface(ABC):
    """Abstract interface for LLM providers.
    
    This interface defines the contract that all LLM implementations must follow,
    allowing for easy switching between different LLM providers.
    """

    @abstractmethod
    async def generate_response(
        self,
        messages: list[dict],
        response_format: type[BaseModel] | None = None,
        tools: list[dict] | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        """Generate a response from the LLM.
        
        Args:
            messages: List of message dictionaries with 'role' and 'content' keys.
                Example: [{"role": "user", "content": "Hello"}]
            response_format: Optional Pydantic model class for structured output.
                If provided, the response will be parsed and validated against this model.
            tools: Optional list of tool definitions for function calling.
                Each tool should be a dictionary following OpenAI's tool format.
            max_tokens: Optional maximum number of tokens to generate in the response.
        
        Returns:
            LLMResponse object containing content, tool_calls, and/or parsed model.
        
        Raises:
            Implementation-specific exceptions for API errors, network issues, etc.
        """
        pass

