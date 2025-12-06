"""OpenAI implementation of LLMInterface."""

import json
import logging
from typing import Any
from pydantic import BaseModel
from openai import AsyncOpenAI
from openai import APIError, APIConnectionError, RateLimitError

from src.settings.llm import LLMSettings
from src.inference.llm_interface import LLMInterface

logger = logging.getLogger(__name__)


class OpenAIClient(LLMInterface):
    """OpenAI implementation of LLMInterface using the official OpenAI SDK."""

    def __init__(self, settings: LLMSettings):
        """Initialize the OpenAI client.
        
        Args:
            settings: LLMSettings instance containing model configuration.
        """
        self.client = AsyncOpenAI()
        self.settings = settings
        logger.debug(
            f"Initialized OpenAIClient with model={settings.openai_model}, "
            f"temperature={settings.openai_temperature}"
        )

    async def generate_response(
        self,
        messages: list[dict],
        response_format: type[BaseModel] | None = None,
        tools: list[dict] | None = None,
        max_tokens: int | None = None,
    ) -> Any:
        """Generate a response from OpenAI's API.
        
        Args:
            messages: List of message dictionaries with 'role' and 'content' keys.
            response_format: Optional Pydantic model class for structured output.
            tools: Optional list of tool definitions for function calling.
            max_tokens: Optional maximum number of tokens to generate in the response.
        
        Returns:
            If response_format is provided, returns an instance of that Pydantic model.
            Otherwise, returns the raw response content string.
        
        Raises:
            APIError: For API-related errors.
            APIConnectionError: For network/connection errors.
            RateLimitError: For rate limit errors.
            ValueError: For invalid response format or parsing errors.
        """
        try:
            # Build API call parameters
            params: dict[str, Any] = {
                "model": self.settings.openai_model,
                "messages": messages,
                "temperature": self.settings.openai_temperature,
            }

            # Handle max_tokens if specified
            if max_tokens is not None:
                params["max_tokens"] = max_tokens
                logger.debug(f"Using max_tokens={max_tokens}")

            # Handle structured output
            if response_format is not None:
                # Convert Pydantic model to JSON schema
                json_schema = response_format.model_json_schema(mode="serialization")
                params["response_format"] = {
                    "type": "json_schema",
                    "json_schema": json_schema,
                }
                logger.debug(f"Using structured output with schema: {json_schema.get('title', 'Unknown')}")

            # Handle tool calling
            if tools is not None:
                params["tools"] = tools
                logger.debug(f"Using {len(tools)} tool(s)")

            # Handle reasoning_effort for o1 models
            if self.settings.reasoning_effort and "o1" in self.settings.openai_model.lower():
                params["reasoning_effort"] = self.settings.reasoning_effort
                logger.debug(f"Using reasoning_effort={self.settings.reasoning_effort}")

            logger.debug(f"Calling OpenAI API with model={params['model']}")
            
            # Make API call
            response = await self.client.chat.completions.create(**params)

            # Extract response content
            if not response.choices:
                raise ValueError("OpenAI API returned no choices")

            message = response.choices[0].message
            content = message.content

            if content is None:
                raise ValueError("OpenAI API returned None content")

            # Handle structured output parsing
            if response_format is not None:
                try:
                    # Parse JSON content into Pydantic model
                    if isinstance(content, str):
                        parsed_data = json.loads(content)
                    else:
                        parsed_data = content
                    
                    return response_format(**parsed_data)
                except (json.JSONDecodeError, ValueError, TypeError) as e:
                    logger.error(f"Failed to parse structured output: {e}, content: {content}")
                    raise ValueError(f"Failed to parse response into {response_format.__name__}: {e}") from e

            # Return raw content for unstructured responses
            return content

        except APIError as e:
            logger.error(f"OpenAI API error: {e}")
            raise
        except APIConnectionError as e:
            logger.error(f"OpenAI connection error: {e}")
            raise
        except RateLimitError as e:
            logger.error(f"OpenAI rate limit error: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error in generate_response: {e}", exc_info=True)
            raise

