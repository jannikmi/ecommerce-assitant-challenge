"""Unit tests for get_product_information orchestrator tool.

These tests verify the product information RAG workflow including:
- Validation of required dependencies
- Successful product information queries
- Error handling for RAG service failures
- Exception handling
- Edge cases (empty queries, long queries)
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from typing import Optional

from assistant_api.agents.orchestrator_tools import get_product_information
from assistant_api.rag.service import RAGService
from assistant_api.rag.exceptions import (
    RAGError,
    ProductInfoRetrievalError,
    PromptRenderingError,
    LLMGenerationError,
)


# Test constants
PRODUCT_QUERY: str = "Tell me about wireless headphones"
LONG_PRODUCT_QUERY: str = "I want to know everything about wireless headphones, including their features, battery life, connectivity options, and pricing" * 10
EMPTY_QUERY: str = ""


@pytest.fixture
def mock_rag_service():
    """Create a mock RAGService."""
    service = MagicMock(spec=RAGService)
    service.query = AsyncMock()
    return service


def _create_rag_response(response_text: str) -> str:
    """Helper to create RAG service response."""
    return response_text


@pytest.mark.asyncio
async def test_get_product_info_missing_rag_service():
    """Test that ValueError is raised when rag_service is not provided."""
    with pytest.raises(ValueError) as exc_info:
        await get_product_information(
            product_query=PRODUCT_QUERY,
            rag_service=None,
        )
    
    assert "required" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_get_product_info_success(mock_rag_service):
    """Test successful product information query."""
    expected_response = "Wireless headphones are available with Bluetooth connectivity, 20-hour battery life, and noise cancellation."
    mock_rag_service.query.return_value = expected_response
    
    result = await get_product_information(
        product_query=PRODUCT_QUERY,
        rag_service=mock_rag_service,
    )
    
    # Verify RAG service was called with correct query
    mock_rag_service.query.assert_called_once_with(PRODUCT_QUERY)
    
    # Verify result matches RAG service response
    assert result == expected_response
    assert len(result) > 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "product_query",
    [
        "Tell me about wireless headphones",
        "What are the best earbuds?",
        "I need information about USB-C chargers",
        "Product details for ergonomic keyboard",
        "Show me wireless earbuds",
    ],
)
async def test_get_product_info_various_queries(
    mock_rag_service,
    product_query,
):
    """Test that product information handles various query formats."""
    expected_response = f"Information about: {product_query}"
    mock_rag_service.query.return_value = expected_response
    
    result = await get_product_information(
        product_query=product_query,
        rag_service=mock_rag_service,
    )
    
    mock_rag_service.query.assert_called_once_with(product_query)
    assert result == expected_response


@pytest.mark.asyncio
async def test_get_product_info_empty_query(mock_rag_service):
    """Test that empty queries are handled (passed through to RAG service)."""
    expected_response = "Please provide a product query."
    mock_rag_service.query.return_value = expected_response
    
    result = await get_product_information(
        product_query=EMPTY_QUERY,
        rag_service=mock_rag_service,
    )
    
    mock_rag_service.query.assert_called_once_with(EMPTY_QUERY)
    assert result == expected_response


@pytest.mark.asyncio
async def test_get_product_info_long_query(mock_rag_service):
    """Test that very long queries are handled correctly."""
    expected_response = "Here is information about wireless headphones."
    mock_rag_service.query.return_value = expected_response
    
    result = await get_product_information(
        product_query=LONG_PRODUCT_QUERY,
        rag_service=mock_rag_service,
    )
    
    mock_rag_service.query.assert_called_once_with(LONG_PRODUCT_QUERY)
    assert result == expected_response


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "rag_exception, expected_message_contains",
    [
        (ProductInfoRetrievalError("No products found"), "error"),
        (PromptRenderingError("Template rendering failed"), "error"),
        (LLMGenerationError("LLM generation failed"), "error"),
        (RAGError("General RAG error"), "error"),
    ],
)
async def test_get_product_info_rag_exceptions(
    mock_rag_service,
    rag_exception,
    expected_message_contains,
):
    """Test that RAG-specific exceptions are handled gracefully."""
    mock_rag_service.query.side_effect = rag_exception
    
    result = await get_product_information(
        product_query=PRODUCT_QUERY,
        rag_service=mock_rag_service,
    )
    
    # Verify RAG service was called
    mock_rag_service.query.assert_called_once_with(PRODUCT_QUERY)
    
    # Verify error message is user-friendly
    assert expected_message_contains in result.lower()
    assert "apologize" in result.lower() or "error" in result.lower()
    assert "retrieving product information" in result.lower()


@pytest.mark.asyncio
async def test_get_product_info_generic_exception(mock_rag_service):
    """Test that generic exceptions are handled gracefully."""
    mock_rag_service.query.side_effect = Exception("Unexpected network error")
    
    result = await get_product_information(
        product_query=PRODUCT_QUERY,
        rag_service=mock_rag_service,
    )
    
    # Verify RAG service was called
    mock_rag_service.query.assert_called_once_with(PRODUCT_QUERY)
    
    # Verify error message is user-friendly
    assert "apologize" in result.lower()
    assert "error" in result.lower()
    assert "retrieving product information" in result.lower()
    # Note: Current implementation includes exception message in response
    assert "network error" in result.lower()


@pytest.mark.asyncio
async def test_get_product_info_connection_error(mock_rag_service):
    """Test that connection errors are handled gracefully."""
    mock_rag_service.query.side_effect = ConnectionError("MCP server unavailable")
    
    result = await get_product_information(
        product_query=PRODUCT_QUERY,
        rag_service=mock_rag_service,
    )
    
    # Verify error message is user-friendly
    assert "apologize" in result.lower()
    assert "error" in result.lower()
    # Note: Current implementation includes exception message in response
    assert "MCP server" in result


@pytest.mark.asyncio
async def test_get_product_info_timeout_error(mock_rag_service):
    """Test that timeout errors are handled gracefully."""
    mock_rag_service.query.side_effect = TimeoutError("Request timed out")
    
    result = await get_product_information(
        product_query=PRODUCT_QUERY,
        rag_service=mock_rag_service,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response_text",
    [
        "Short response",
        "This is a longer response with more detailed information about the product including features, specifications, and pricing details.",
        "Response with special characters: !@#$%^&*()",
        "Response with unicode: 你好 世界 🌍",
        "Response with\nnewlines\nand\t tabs",
    ],
)
async def test_get_product_info_various_response_formats(
    mock_rag_service,
    response_text,
):
    """Test that various response formats from RAG service are handled correctly."""
    mock_rag_service.query.return_value = response_text
    
    result = await get_product_information(
        product_query=PRODUCT_QUERY,
        rag_service=mock_rag_service,
    )
    
    assert result == response_text


@pytest.mark.asyncio
async def test_get_product_info_preserves_response_exactly(mock_rag_service):
    """Test that the tool preserves the exact response from RAG service."""
    # Response with formatting that should be preserved
    formatted_response = """Wireless Headphones

Features:
- Bluetooth 5.0
- 20-hour battery life
- Noise cancellation

Price: $99.99"""
    
    mock_rag_service.query.return_value = formatted_response
    
    result = await get_product_information(
        product_query=PRODUCT_QUERY,
        rag_service=mock_rag_service,
    )
    
    assert result == formatted_response
    assert "\n" in result
    assert "Features:" in result


@pytest.mark.asyncio
async def test_get_product_info_query_with_special_characters(mock_rag_service):
    """Test that queries with special characters are handled correctly."""
    special_query = "What about headphones with 50% discount? (Best deal!)"
    expected_response = "Here is information about discounted headphones."
    mock_rag_service.query.return_value = expected_response
    
    result = await get_product_information(
        product_query=special_query,
        rag_service=mock_rag_service,
    )
    
    mock_rag_service.query.assert_called_once_with(special_query)
    assert result == expected_response


@pytest.mark.asyncio
async def test_get_product_info_multiple_calls_same_service(mock_rag_service):
    """Test that the same RAG service can handle multiple calls."""
    queries = [
        "Tell me about headphones",
        "What about earbuds?",
        "Show me keyboards",
    ]
    responses = [
        "Headphones information",
        "Earbuds information",
        "Keyboards information",
    ]
    
    mock_rag_service.query.side_effect = responses
    
    for query, expected_response in zip(queries, responses):
        result = await get_product_information(
            product_query=query,
            rag_service=mock_rag_service,
        )
        assert result == expected_response
    
    # Verify all queries were called
    assert mock_rag_service.query.call_count == len(queries)

