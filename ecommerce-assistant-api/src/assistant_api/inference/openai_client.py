"""OpenAI implementation of LLMInterface."""

import json
import logging
from typing import Any, List, Dict
from pydantic import BaseModel
from openai import AsyncOpenAI
from openai import APIError, APIConnectionError, RateLimitError

from assistant_api.settings.llm import LLMSettings
from assistant_api.inference.llm_interface import LLMInterface, LLMResponse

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
    ) -> LLMResponse:
        """Generate a response from OpenAI's API.
        
        Args:
            messages: List of message dictionaries with 'role' and 'content' keys.
            response_format: Optional Pydantic model class for structured output.
            tools: Optional list of tool definitions for function calling.
            max_tokens: Optional maximum number of tokens to generate in the response.
        
        Returns:
            LLMResponse containing content, tool_calls, and/or parsed model.
        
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
                
                # OpenAI requires 'name' in json_schema. Pydantic puts it in 'title' by default.
                schema_name = json_schema.get("title", response_format.__name__)
                
                # OpenAI requires additionalProperties: false for all object schemas
                # Recursively add additionalProperties: false to all object definitions
                def add_additional_properties_false(schema: dict) -> dict:
                    """Recursively add additionalProperties: false to all object schemas."""
                    if not isinstance(schema, dict):
                        return schema
                    
                    # Create a copy to avoid modifying while iterating
                    result = schema.copy()
                    
                    # Add additionalProperties: false to object types
                    # Always set to false, even if it already exists (OpenAI requirement)
                    if result.get("type") == "object":
                        result["additionalProperties"] = False
                    
                    # Process allOf, anyOf, oneOf arrays - these are critical for Optional types
                    for union_key in ["allOf", "anyOf", "oneOf"]:
                        if union_key in result:
                            result[union_key] = [
                                add_additional_properties_false(item) if isinstance(item, dict) else item
                                for item in result[union_key]
                            ]
                    
                    # Process properties
                    if "properties" in result:
                        processed_props = {}
                        for prop_key, prop_value in result["properties"].items():
                            if isinstance(prop_value, dict):
                                processed_props[prop_key] = add_additional_properties_false(prop_value)
                            else:
                                processed_props[prop_key] = prop_value
                        result["properties"] = processed_props
                    
                    # Process items (for arrays)
                    if "items" in result:
                        if isinstance(result["items"], dict):
                            result["items"] = add_additional_properties_false(result["items"])
                        elif isinstance(result["items"], list):
                            result["items"] = [
                                add_additional_properties_false(item) if isinstance(item, dict) else item
                                for item in result["items"]
                            ]
                    
                    # Process definitions (for nested models)
                    if "definitions" in result:
                        processed_defs = {}
                        for def_key, def_value in result["definitions"].items():
                            if isinstance(def_value, dict):
                                processed_defs[def_key] = add_additional_properties_false(def_value)
                            else:
                                processed_defs[def_key] = def_value
                        result["definitions"] = processed_defs
                    
                    # Recursively process all other dict values that we haven't processed yet
                    processed_keys = {"type", "properties", "items", "definitions", "allOf", "anyOf", "oneOf", "additionalProperties", "$ref", "title", "description"}
                    for key, value in result.items():
                        if key not in processed_keys:
                            if isinstance(value, dict):
                                result[key] = add_additional_properties_false(value)
                            elif isinstance(value, list):
                                result[key] = [
                                    add_additional_properties_false(item) if isinstance(item, dict) else item
                                    for item in value
                                ]
                    
                    return result
                
                json_schema = add_additional_properties_false(json_schema)
                
                # OpenAI strict mode requires 'required' to include all property keys
                # Add all properties to required array if it doesn't exist or is incomplete
                if "properties" in json_schema:
                    all_property_keys = set(json_schema["properties"].keys())
                    if "required" not in json_schema:
                        json_schema["required"] = list(all_property_keys)
                    else:
                        # Ensure all properties are in required array
                        existing_required = set(json_schema["required"])
                        missing_required = all_property_keys - existing_required
                        if missing_required:
                            json_schema["required"].extend(sorted(missing_required))
                
                params["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema_name,
                        "schema": json_schema,
                        "strict": True
                    }
                }
                logger.debug(f"Using structured output with schema: {schema_name}")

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
            tool_calls = message.tool_calls
            
            # Validate content is not None (unless tool_calls are present, which is valid)
            if content is None and not tool_calls:
                raise ValueError("OpenAI API returned None content")
            
            result = LLMResponse(content=content)

            if tool_calls:
                # Convert tool calls to dict format
                result.tool_calls = [
                    {
                        "id": tc.id,
                        "type": tc.type,
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments
                        }
                    }
                    for tc in tool_calls
                ]
            
            # If no tool calls and response_format requested, parse the content
            if response_format is not None and not result.tool_calls:
                if content is None:
                     raise ValueError("OpenAI API returned None content for structured output")
                
                try:
                    # Parse JSON content into Pydantic model
                    if isinstance(content, str):
                        parsed_data = json.loads(content)
                    else:
                        parsed_data = content
                    
                    result.parsed = response_format(**parsed_data)
                except (json.JSONDecodeError, ValueError, TypeError) as e:
                    logger.error(f"Failed to parse structured output: {e}, content: {content}")
                    raise ValueError(f"Failed to parse response into {response_format.__name__}: {e}") from e

            return result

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

