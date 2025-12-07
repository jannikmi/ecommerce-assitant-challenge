"""Integration tests for OpenAIClient that call the real OpenAI API."""

import pytest
from environs import Env
from pydantic import BaseModel

from assistant_api.inference.openai_client import OpenAIClient
from assistant_api.inference.llm_interface import LLMResponse
from assistant_api.settings.llm import LLMSettings


class GreetingResponse(BaseModel):
    """Simple Pydantic model for testing structured output in integration tests."""
    greeting: str
    language: str


# Check if OPENAI_API_KEY is available using environs
# Note: .env file is already loaded in tests/__init__.py
env = Env()
OPENAI_API_KEY = env.str("OPENAI_API_KEY", default=None)
skip_if_no_api_key = pytest.mark.skipif(
    not OPENAI_API_KEY,
    reason="OPENAI_API_KEY environment variable not set",
)


@pytest.fixture
def llm_settings():
    """Create LLMSettings for integration testing."""
    return LLMSettings(
        openai_model="gpt-4o-mini",
        openai_temperature=0.2,
        reasoning_effort="low",
    )


@pytest.fixture
def openai_client(llm_settings):
    """Create OpenAIClient instance for integration testing."""
    return OpenAIClient(llm_settings)


@pytest.mark.asyncio
@pytest.mark.integration
@skip_if_no_api_key
async def test_generate_response_hello_world(openai_client):
    """Basic hello world test - simple text generation."""
    messages = [{"role": "user", "content": "Say hello in one word"}]

    result = await openai_client.generate_response(messages)

    assert isinstance(result, LLMResponse)
    assert result.content is not None
    assert len(result.content) > 0
    # Should contain some form of greeting
    assert any(word in result.content.lower() for word in ["hello", "hi", "hey"])


@pytest.mark.asyncio
@pytest.mark.integration
@skip_if_no_api_key
async def test_generate_response_structured_output(openai_client):
    """Test structured output with real API."""
    messages = [
        {
            "role": "user",
            "content": "Return a greeting in English. Use greeting='Hello' and language='English'"
        }
    ]

    result = await openai_client.generate_response(messages, response_format=GreetingResponse)

    assert isinstance(result, LLMResponse)
    assert result.parsed is not None
    assert isinstance(result.parsed, GreetingResponse)
    assert result.parsed.greeting == "Hello"
    assert result.parsed.language == "English"


@pytest.mark.asyncio
@pytest.mark.integration
@skip_if_no_api_key
async def test_generate_response_simple_conversation(openai_client):
    """Test a simple multi-turn conversation."""
    messages = [
        {"role": "user", "content": "What is 2+2?"},
    ]

    result = await openai_client.generate_response(messages)

    assert isinstance(result, LLMResponse)
    assert result.content is not None
    assert "4" in result.content or "four" in result.content.lower()

