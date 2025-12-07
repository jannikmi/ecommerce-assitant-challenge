"""Unit tests for OpenAIClient with mocked OpenAI API."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from pydantic import BaseModel
from openai import APIError, APIConnectionError, RateLimitError

from assistant_api.inference.openai_client import OpenAIClient
from assistant_api.inference.llm_interface import LLMResponse
from assistant_api.settings.llm import LLMSettings


class SimpleResponse(BaseModel):
    """Simple Pydantic model for testing structured output."""
    message: str
    count: int


@pytest.fixture
def llm_settings():
    """Create LLMSettings for testing."""
    return LLMSettings(
        openai_model="gpt-4o-mini",
        openai_temperature=0.2,
        reasoning_effort="low",
    )


@pytest.fixture
def openai_client(llm_settings):
    """Create OpenAIClient instance for testing."""
    return OpenAIClient(llm_settings)


@pytest.mark.asyncio
async def test_generate_response_basic_text(openai_client):
    """Test basic text generation without structured output or tools."""
    messages = [{"role": "user", "content": "Say hello"}]
    expected_content = "Hello! How can I help you?"

    # Mock the OpenAI client
    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = expected_content
    mock_choice.message.tool_calls = None
    mock_response.choices = [mock_choice]

    with patch.object(openai_client.client.chat.completions, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        result = await openai_client.generate_response(messages)

        assert isinstance(result, LLMResponse)
        assert result.content == expected_content
        assert result.parsed is None
        assert result.tool_calls is None or result.tool_calls == []
        mock_create.assert_called_once()
        call_args = mock_create.call_args
        assert call_args.kwargs["model"] == "gpt-4o-mini"
        assert call_args.kwargs["temperature"] == 0.2
        assert call_args.kwargs["messages"] == messages
        assert "response_format" not in call_args.kwargs
        assert "tools" not in call_args.kwargs


@pytest.mark.asyncio
async def test_generate_response_with_structured_output(openai_client):
    """Test structured output with Pydantic model."""
    messages = [{"role": "user", "content": "Return a greeting"}]
    json_content = '{"message": "Hello", "count": 5}'

    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = json_content
    mock_response.choices = [mock_choice]

    with patch.object(openai_client.client.chat.completions, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        result = await openai_client.generate_response(messages, response_format=SimpleResponse)

        assert isinstance(result, LLMResponse)
        assert result.parsed is not None
        assert isinstance(result.parsed, SimpleResponse)
        assert result.parsed.message == "Hello"
        assert result.parsed.count == 5
        assert result.content == json_content
        call_args = mock_create.call_args
        assert "response_format" in call_args.kwargs
        assert call_args.kwargs["response_format"]["type"] == "json_schema"


@pytest.mark.asyncio
async def test_generate_response_with_tools(openai_client):
    """Test tool calling."""
    messages = [{"role": "user", "content": "What's the weather?"}]
    tools = [
        {
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "Get the weather",
                "parameters": {"type": "object", "properties": {}}
            }
        }
    ]
    expected_content = "I'll check the weather for you."

    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = expected_content
    mock_choice.message.tool_calls = None
    mock_response.choices = [mock_choice]

    with patch.object(openai_client.client.chat.completions, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        result = await openai_client.generate_response(messages, tools=tools)

        assert isinstance(result, LLMResponse)
        assert result.content == expected_content
        assert result.tool_calls is None or result.tool_calls == []  # No tool calls in this mock response
        call_args = mock_create.call_args
        assert call_args.kwargs["tools"] == tools


@pytest.mark.asyncio
async def test_generate_response_with_structured_output_and_tools(openai_client):
    """Test combined structured output and tool calling."""
    messages = [{"role": "user", "content": "Process this"}]
    tools = [{"type": "function", "function": {"name": "process", "description": "Process data"}}]
    json_content = '{"message": "Processed", "count": 10}'

    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = json_content
    mock_response.choices = [mock_choice]

    with patch.object(openai_client.client.chat.completions, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        result = await openai_client.generate_response(
            messages, response_format=SimpleResponse, tools=tools
        )

        assert isinstance(result, LLMResponse)
        assert result.parsed is not None
        assert isinstance(result.parsed, SimpleResponse)
        assert result.parsed.message == "Processed"
        assert result.content == json_content
        call_args = mock_create.call_args
        assert "response_format" in call_args.kwargs
        assert call_args.kwargs["tools"] == tools


@pytest.mark.asyncio
async def test_generate_response_api_error(openai_client):
    """Test error handling for API errors."""
    messages = [{"role": "user", "content": "Test"}]

    with patch.object(openai_client.client.chat.completions, "create", new_callable=AsyncMock) as mock_create:
        mock_create.side_effect = APIError(message="API error", request=None, body=None)

        with pytest.raises(APIError):
            await openai_client.generate_response(messages)


@pytest.mark.asyncio
async def test_generate_response_connection_error(openai_client):
    """Test error handling for connection errors."""
    messages = [{"role": "user", "content": "Test"}]

    with patch.object(openai_client.client.chat.completions, "create", new_callable=AsyncMock) as mock_create:
        mock_create.side_effect = APIConnectionError(request=None)

        with pytest.raises(APIConnectionError):
            await openai_client.generate_response(messages)


@pytest.mark.asyncio
async def test_generate_response_rate_limit_error(openai_client):
    """Test error handling for rate limit errors."""
    messages = [{"role": "user", "content": "Test"}]

    with patch.object(openai_client.client.chat.completions, "create", new_callable=AsyncMock) as mock_create:
        # RateLimitError is a subclass of APIStatusError
        # We'll create a simple mock exception for testing
        from unittest.mock import MagicMock
        
        # Create a mock response object
        mock_response = MagicMock()
        mock_response.status_code = 429
        
        # Create RateLimitError - it needs response, body, and message
        rate_limit_error = RateLimitError(
            response=mock_response,
            body={"error": {"message": "Rate limit exceeded"}},
            message="Rate limit exceeded"
        )
        mock_create.side_effect = rate_limit_error

        with pytest.raises(RateLimitError):
            await openai_client.generate_response(messages)


@pytest.mark.asyncio
async def test_generate_response_invalid_json_for_structured_output(openai_client):
    """Test error handling when structured output JSON is invalid."""
    messages = [{"role": "user", "content": "Test"}]
    invalid_json = "not valid json"

    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = invalid_json
    mock_response.choices = [mock_choice]

    with patch.object(openai_client.client.chat.completions, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        with pytest.raises(ValueError, match="Failed to parse response"):
            await openai_client.generate_response(messages, response_format=SimpleResponse)


@pytest.mark.asyncio
async def test_generate_response_no_choices(openai_client):
    """Test error handling when API returns no choices."""
    messages = [{"role": "user", "content": "Test"}]

    mock_response = MagicMock()
    mock_response.choices = []

    with patch.object(openai_client.client.chat.completions, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        with pytest.raises(ValueError, match="no choices"):
            await openai_client.generate_response(messages)


@pytest.mark.asyncio
async def test_generate_response_none_content(openai_client):
    """Test error handling when API returns None content."""
    messages = [{"role": "user", "content": "Test"}]

    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = None
    mock_choice.message.tool_calls = None  # Explicitly set to None to ensure error is raised
    mock_response.choices = [mock_choice]

    with patch.object(openai_client.client.chat.completions, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        with pytest.raises(ValueError, match="None content"):
            await openai_client.generate_response(messages)


@pytest.mark.asyncio
async def test_generate_response_reasoning_effort_for_o1_model():
    """Test that reasoning_effort is included for o1 models."""
    settings = LLMSettings(
        openai_model="o1-mini",
        openai_temperature=0.2,
        reasoning_effort="low",
    )
    client = OpenAIClient(settings)
    messages = [{"role": "user", "content": "Test"}]

    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = "Response"
    mock_response.choices = [mock_choice]

    with patch.object(client.client.chat.completions, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        await client.generate_response(messages)

        call_args = mock_create.call_args
        assert call_args.kwargs["reasoning_effort"] == "low"


@pytest.mark.asyncio
async def test_generate_response_no_reasoning_effort_for_non_o1_model(openai_client):
    """Test that reasoning_effort is not included for non-o1 models."""
    messages = [{"role": "user", "content": "Test"}]

    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = "Response"
    mock_response.choices = [mock_choice]

    with patch.object(openai_client.client.chat.completions, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        await openai_client.generate_response(messages)

        call_args = mock_create.call_args
        assert "reasoning_effort" not in call_args.kwargs

