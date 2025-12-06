"""Abstract base class for LLM providers."""

from abc import ABC, abstractmethod
from typing import Any
from pydantic import BaseModel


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
    ) -> Any:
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
            If response_format is provided, returns an instance of that Pydantic model.
            Otherwise, returns the raw response from the LLM.
        
        Raises:
            Implementation-specific exceptions for API errors, network issues, etc.
        """
        pass

