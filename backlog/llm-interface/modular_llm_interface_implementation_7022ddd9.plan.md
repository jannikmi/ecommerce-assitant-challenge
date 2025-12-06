---
name: Modular LLM Interface Implementation
overview: Implement a modular LLM interface with an abstract base class and OpenAI client implementation, supporting structured outputs and tool calling for the agent framework.
todos:
  - id: create-inference-directory
    content: Create src/inference/ directory and __init__.py file
    status: pending
  - id: implement-llm-interface
    content: Implement LLMInterface abstract base class in src/inference/llm_interface.py with generate_response method signature
    status: pending
  - id: implement-openai-client-basic
    content: Implement OpenAIClient class with basic initialization and generate_response method for simple text generation
    status: pending
  - id: add-structured-output
    content: Add structured output support to OpenAIClient using Pydantic models and OpenAI response_format parameter
    status: pending
  - id: add-tool-calling
    content: Add tool calling support to OpenAIClient using OpenAI tools parameter
    status: pending
  - id: add-error-handling
    content: Add comprehensive error handling and logging to OpenAIClient
    status: pending
  - id: update-exports
    content: Update src/inference/__init__.py to export LLMInterface and OpenAIClient
    status: pending
  - id: write-tests
    content: Create unit tests in tests/inference/ for LLMInterface and OpenAIClient with mocked OpenAI client
    status: pending
---

# Modular LLM Interface Implementation Plan

## Overview

Create a modular LLM interface abstraction layer that allows easy switching between different LLM providers. The implementation includes an abstract base class (`LLMInterface`) and a concrete OpenAI implementation (`OpenAIClient`) that uses the official OpenAI SDK.

## Files to Create

### 1. `src/inference/__init__.py`

**Purpose**: Package initialization file to make `inference` a Python package.

**Content**:

- Export `LLMInterface` and `OpenAIClient` classes for easy imports

### 2. `src/inference/llm_interface.py`

**Purpose**: Abstract base class defining the contract for all LLM providers.

**Implementation Details**:

- Use `ABC` and `abstractmethod` from `abc` module
- Define `generate_response` method with:
  - `messages: list[dict] `- List of message dictionaries with `role` and `content` keys
  - `response_format: type[BaseModel] | None = None` - Optional Pydantic model for structured output
  - `tools: list[dict] | None = None` - Optional list of tool definitions for function calling
  - Return type: `Any` (will be the Pydantic model instance if `response_format` provided, otherwise the raw response)
- Add proper type hints using `typing` module
- Include docstring explaining the interface contract

**Key Design Decisions**:

- Use `type[BaseModel]` for response_format to allow passing Pydantic model classes
- Return `Any` to accommodate both structured (Pydantic) and unstructured responses
- Make all parameters except `messages` optional to support various use cases

### 3. `src/inference/openai_client.py`

**Purpose**: Concrete implementation of `LLMInterface` using OpenAI's official SDK.

**Implementation Details**:

- Import `AsyncOpenAI` from `openai` package
- Import `LLMSettings` from `src.settings.llm`
- Initialize `AsyncOpenAI()` client in `__init__` (no API key needed if using environment variable)
- Store `LLMSettings` instance for configuration access
- Implement `generate_response` method:
  - Build OpenAI API call parameters:
    - `model`: from `self.settings.openai_model`
    - `messages`: pass through directly
    - `temperature`: from `self.settings.openai_temperature`
    - `tools`: pass through if provided
    - `response_format`: handle structured output
  - For structured outputs (`response_format` provided):
    - Use OpenAI SDK's structured output feature
    - Convert Pydantic model to OpenAI's response format schema
    - Parse response into Pydantic model instance
  - For tool calling:
    - Pass `tools` parameter directly to API call
    - Handle tool calls in response if present
  - Handle `reasoning_effort` setting if model supports it (o1 models)
  - Return parsed Pydantic model if `response_format` provided, otherwise return raw response
- Add error handling for API errors (network, rate limits, invalid requests)
- Add logging for debugging (import logging module)

**Key Implementation Notes**:

- Use `client.chat.completions.create()` for the main API call
- For structured outputs: Use `response_format={"type": "json_schema", "json_schema": {...}}` format
- Convert Pydantic model to JSON schema using `model.model_json_schema()` or `model.model_json_schema(mode='serialization')`
- Parse response using `response.choices[0].message.content` and validate against Pydantic model
- For o1 models: Include `reasoning_effort` parameter if `self.settings.reasoning_effort` is set
- Handle both streaming and non-streaming responses (start with non-streaming)

**Error Handling**:

- Catch `openai.APIError` and related exceptions
- Log errors with context (request parameters, error message)
- Re-raise with meaningful error messages or wrap in custom exception

### 4. Update `src/inference/__init__.py`

**Purpose**: Export public API for easy imports.

**Content**:

```python
from src.inference.llm_interface import LLMInterface
from src.inference.openai_client import OpenAIClient

__all__ = ["LLMInterface", "OpenAIClient"]
```

## Testing Considerations

### Test Setup

1. **`tests/__init__.py`**: 

   - Load `.env` file using `environs` library at module level
   - Import `Env` from `environs`
   - Initialize `Env()` and call `env.read_env()` to load `.env` file
   - This ensures `OPENAI_API_KEY` and other environment variables are loaded before any tests run
   - Example:
     ```python
     from environs import Env
     env = Env()
     env.read_env()  # Load .env file
     ```


### Unit Tests to Create (in `tests/inference/`)

1. **`tests/inference/__init__.py`**: Package initialization (empty or minimal)
2. **`test_llm_interface.py`**: Test that `LLMInterface` cannot be instantiated directly
3. **`test_openai_client.py`**: 

   - Mock `AsyncOpenAI` client for unit tests
   - Test `generate_response` with:
     - Basic text generation (no structured output, no tools)
     - Structured output (with Pydantic model)
     - Tool calling (with tools parameter)
     - Combined structured output + tools
     - Error handling (API errors, network errors)
   - Test that settings are correctly applied (model, temperature, reasoning_effort)
   - Test Pydantic model parsing and validation

### Integration Tests (in `tests/inference/`)

4. **`test_openai_client_integration.py`**: 

   - Basic "hello world" integration tests that call the **real OpenAI API** (no mocking)
   - Require `OPENAI_API_KEY` environment variable (loaded from `.env` via `tests/__init__.py`)
   - Test basic `generate_response` with simple messages (e.g., "Say hello")
   - Test structured output with a simple Pydantic model
   - Mark tests with `@pytest.mark.integration` for optional skipping
   - Use minimal, cost-effective prompts to keep API costs low
   - Skip tests if `OPENAI_API_KEY` is not set (use `pytest.skip` or check env var)
   - These tests verify the actual integration with OpenAI's API

### Test Structure

- Use `pytest` and `pytest-asyncio` (already in dependencies)
- Mock `AsyncOpenAI` using `unittest.mock` or `pytest-mock` for unit tests
- Use real OpenAI API for integration tests (no mocking)
- Create sample Pydantic models for testing structured outputs
- Test both success and error paths
- Environment variables loaded via `environs` in `tests/__init__.py`

## Integration Points

### Future Integration

- `BaseAgent` (in `src/agent_base/base.py`) will use `LLMInterface` as dependency
- Agents will pass Pydantic schemas for structured outputs
- Agents will pass MCP tool definitions as `tools` parameter
- Settings will be loaded from environment variables via `LLMSettings`

## Dependencies

- `openai>=2.9.0` (already in `pyproject.toml`)
- `pydantic>=2.12.5` (already in `pyproject.toml`)
- `environs` (needs to be added to `pyproject.toml` for loading `.env` files in tests)
- Standard library: `abc`, `typing`, `logging`

## Implementation Order

1. Create `src/inference/` directory structure
2. Create `tests/__init__.py` with environs setup to load `.env` and `OPENAI_API_KEY`
3. Implement `LLMInterface` abstract base class
4. Implement `OpenAIClient` with basic functionality
5. Add structured output support
6. Add tool calling support
7. Add error handling and logging
8. Update `__init__.py` exports
9. Write unit tests with mocked OpenAI client
10. Write integration tests with real OpenAI API (hello world tests)

## Notes

- The OpenAI SDK's structured output feature uses `response_format` parameter with JSON schema
- Tool calling uses the `tools` parameter with OpenAI's tool definition format
- The `reasoning_effort` setting is specific to o1 models and should be conditionally applied
- All async methods should use proper `await` syntax
- Type hints should be comprehensive for better IDE support and type checking