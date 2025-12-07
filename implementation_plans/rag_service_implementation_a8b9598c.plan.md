---
name: RAG Service Implementation
overview: Create a lightweight RAG service class for product information queries that bypasses the Agent framework, directly calls MCP tools, renders prompts, and generates LLM responses without session history or tool calling loops.
todos: []
---

# RAG Service Implementation for Product Information Queries

## Overview

Create a lightweight RAG (Retrieval-Augmented Generation) service that handles product information queries without the overhead of the Agent framework. Unlike agents, RAG queries are stateless (no session history) and don't require tool calling loops (MCP tool is called directly).

## Design Decision

The `Agent` class is designed for:

- Multi-turn conversations with session history
- Complex tool calling workflows
- Structured outputs

RAG queries need:

- Stateless execution (no session history)
- Direct MCP tool call (not via tool calling loop)
- Free-form text responses (not structured outputs)

**Solution**: Create a dedicated `RAGService` class that directly uses `LLMInterface` and `ToolRegistry` without the Agent framework.

## Implementation Plan

### 1. Create RAG Service Module

**File:** `ecommerce-assistant-api/src/assistant_api/rag/__init__.py` (new directory)

Create the module structure.

**File:** `ecommerce-assistant-api/src/assistant_api/rag/service.py` (new file)

Create `RAGService` class with the following structure:

```python
class RAGService:
    """
    Lightweight RAG service for product information queries.
    
    Unlike Agent, this service:
 - Does not maintain session history
 - Calls MCP tools directly (not via tool calling loop)
 - Returns free-form text responses (not structured outputs)
    """
    
    def __init__(
        self,
        llm: LLMInterface,
        tool_registry: ToolRegistry,
        prompt_template_path: Path
    ):
        """Initialize RAG service with LLM, tool registry, and prompt template."""
        
    async def query(
        self,
        product_query: str,
        top_k: int = 3
    ) -> str:
        """
        Perform RAG query for product information.
        
        Steps:
  1. Call MCP tool 'get_product_info' to retrieve product information
  2. Render prompt template with product_info and user_query
  3. Call LLM with rendered prompt (no structured output, no tools)
  4. Return text response
        
        Args:
            product_query: User's product query/question
            top_k: Number of top matching products to retrieve (default: 3)
            
        Returns:
            Text response from LLM based on retrieved product information
            
        Raises:
            RAGError: If MCP tool call fails, prompt rendering fails, or LLM call fails
        """
```

**Key Implementation Details:**

1. **MCP Tool Call:**

                                                - Use `tool_registry.execute_tool("get_product_info", {"product_query": product_query, "top_k": top_k})`
                                                - Parse the response to extract `product_information` field
                                                - Handle errors gracefully (no matches, MCP connection issues)

2. **Prompt Rendering:**

                                                - Use `PromptTemplate` class (same as agents)
                                                - Load template from `prompt_template_path`
                                                - Render system prompt with variables: `{"product_information": ...}` (no user_query in system prompt)
                                                - User query goes in a separate user message (standard messaging format)

3. **LLM Call:**

                                                - Call `llm.generate_response()` with:
                                                                                - `messages`: `[{"role": "system", "content": rendered_system_prompt}, {"role": "user", "content": product_query}]`
                                                                                - `response_format`: `None` (free-form text, not structured)
                                                                                - `tools`: `None` (no tool calling)
                                                - Extract `content` from `LLMResponse`
                                                - Return the text response

4. **Error Handling:**

                                                - Create `RAGError` exception class in `ecommerce-assistant-api/src/assistant_api/rag/exceptions.py`
                                                - Handle: MCP tool errors, prompt rendering errors, LLM errors
                                                - Log errors with context (product_query, top_k)

### 2. Create RAG Exceptions

**File:** `ecommerce-assistant-api/src/assistant_api/rag/exceptions.py` (new file)

```python
class RAGError(Exception):
    """Base exception for RAG service errors."""
    pass

class ProductInfoRetrievalError(RAGError):
    """Raised when product information retrieval fails."""
    pass

class PromptRenderingError(RAGError):
    """Raised when prompt template rendering fails."""
    pass

class LLMGenerationError(RAGError):
    """Raised when LLM response generation fails."""
    pass
```

### 3. Update Imports and Dependencies

**File:** `ecommerce-assistant-api/src/assistant_api/rag/__init__.py`

```python
from assistant_api.rag.service import RAGService
from assistant_api.rag.exceptions import RAGError, ProductInfoRetrievalError, PromptRenderingError, LLMGenerationError

__all__ = [
    "RAGService",
    "RAGError",
    "ProductInfoRetrievalError",
    "PromptRenderingError",
    "LLMGenerationError",
]
```

### 4. Integration Points (Future)

This service will be integrated into the API server in a future step. For now, the service is created as a standalone, reusable component.

**Future Integration:**

- Add RAG service to FastAPI app state (similar to agents)
- Create endpoint or routing logic to use RAG service for product queries
- Handle tool calls in API response format (even though RAG calls MCP directly, we should log it)

## File Structure

```
ecommerce-assistant-api/src/assistant_api/
├── rag/
│   ├── __init__.py          # Module exports
│   ├── service.py           # RAGService class
│   └── exceptions.py        # RAG-specific exceptions
```

## Dependencies

- `LLMInterface` - For LLM calls
- `ToolRegistry` - For MCP tool execution
- `PromptTemplate` - For prompt rendering (from `agent_base.prompts`)
- `Path` - For template file path handling
- Logging module - For error logging

## Testing Considerations

- Mock `LLMInterface` to return predictable responses
- Mock `ToolRegistry` to return test product information
- Test error handling (MCP failures, LLM failures, empty product info)
- Test prompt rendering with various product information lengths
- Test with different `top_k` values

## Design Principles

1. **Separation of Concerns**: RAG service is independent of Agent framework
2. **Reusability**: Service can be used directly or integrated into API
3. **Simplicity**: No unnecessary abstractions (no session history, no tool loops)
4. **Error Handling**: Clear exception hierarchy for different failure modes
5. **Logging**: Comprehensive logging for debugging and observability

## Key Differences from Agent Class

| Feature | Agent | RAGService |

|---------|-------|------------|

| Session History | Yes (InMemoryStateStore) | No (stateless) |

| Tool Calling | Yes (via LLM tool calling) | No (direct MCP call) |

| Structured Output | Yes (Pydantic models) | No (free-form text) |

| Prompt Variables | From structured input | Direct parameters |

| Max Loops | Yes (for tool calling) | No (single LLM call) |

| Complexity | High (full agent framework) | Low (simple service) |