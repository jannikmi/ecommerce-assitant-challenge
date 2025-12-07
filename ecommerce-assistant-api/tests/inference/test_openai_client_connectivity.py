"""Basic connectivity tests for OpenAIClient that call the real OpenAI API.

These are minimal tests to verify basic functionality without mocking.
Configured to use the cheapest model (gpt-3.5-turbo) with limited output tokens
for cost efficiency.
"""

import pytest
from environs import Env

from assistant_api.inference.openai_client import OpenAIClient
from assistant_api.inference.llm_interface import LLMResponse
from assistant_api.settings.llm import LLMSettings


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
    """Create LLMSettings for connectivity testing with cheapest model."""
    return LLMSettings(
        openai_model="gpt-3.5-turbo",  # Cheapest model available
        openai_temperature=0.2,
        reasoning_effort="low",
    )


@pytest.fixture
def openai_client(llm_settings):
    """Create OpenAIClient instance for connectivity testing."""
    return OpenAIClient(llm_settings)


@pytest.mark.asyncio
@pytest.mark.integration
@skip_if_no_api_key
async def test_hello_world_basic(openai_client):
    """Basic hello world test - simplest possible API call with limited tokens."""
    messages = [{"role": "user", "content": "Say hello"}]

    result = await openai_client.generate_response(messages, max_tokens=10)

    assert isinstance(result, LLMResponse)
    assert result.content is not None
    assert len(result.content) > 0

