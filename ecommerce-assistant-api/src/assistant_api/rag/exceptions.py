"""Exceptions for RAG service errors."""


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

