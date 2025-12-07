"""RAG service for product information queries."""

import json
import logging
from pathlib import Path
from typing import Any

from assistant_api.agent_base.prompts import PromptTemplate
from assistant_api.agent_base.tools import ToolRegistry
from assistant_api.inference.llm_interface import LLMInterface
from assistant_api.rag.exceptions import (
    LLMGenerationError,
    ProductInfoRetrievalError,
    PromptRenderingError,
    RAGError,
)

logger = logging.getLogger(__name__)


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
        """Initialize RAG service with LLM, tool registry, and prompt template.
        
        Args:
            llm: LLM interface for generating responses
            tool_registry: Tool registry for MCP tool execution
            prompt_template_path: Path to the prompt template file
        """
        self.llm = llm
        self.tool_registry = tool_registry
        self.prompt_template = PromptTemplate(prompt_template_path)
    
    async def query(
        self,
        product_query: str,
        top_k: int = 3
    ) -> str:
        """
        Perform RAG query for product information.
        
        Steps:
        1. Call MCP tool 'get_product_info' to retrieve product information
        2. Render prompt template with product_info (no user_query in system prompt)
        3. Call LLM with rendered system prompt and user query as separate messages
        4. Return text response
        
        Args:
            product_query: User's product query/question
            top_k: Number of top matching products to retrieve (default: 3)
            
        Returns:
            Text response from LLM based on retrieved product information
            
        Raises:
            RAGError: If MCP tool call fails, prompt rendering fails, or LLM call fails
        """
        logger.info(f"Processing RAG query: {product_query[:50]}... (top_k={top_k})")
        
        try:
            # Step 1: Retrieve product information via MCP tool
            product_information = await self._retrieve_product_info(product_query, top_k)
            
            # Step 2: Render system prompt with product information
            system_prompt = self._render_prompt(product_information)
            
            # Step 3: Call LLM with standard messaging format
            response = await self._generate_response(system_prompt, product_query)
            
            logger.info("RAG query completed successfully")
            return response
            
        except RAGError:
            # Re-raise RAG-specific errors
            raise
        except Exception as e:
            logger.error(f"Unexpected error in RAG query: {e}", exc_info=True)
            raise RAGError(f"Unexpected error during RAG query: {e}") from e
    
    async def _retrieve_product_info(self, product_query: str, top_k: int) -> str:
        """Retrieve product information using MCP tool.
        
        Args:
            product_query: User's product query
            top_k: Number of top matching products to retrieve
            
        Returns:
            Product information string (concatenated content from matching files)
            
        Raises:
            ProductInfoRetrievalError: If tool call fails or no product information found
        """
        try:
            # Call MCP tool - FastMCP expects {"input": {...}} format
            result = await self.tool_registry.execute_tool(
                "get_product_info",
                {"input": {"product_query": product_query, "top_k": top_k}}
            )
            
            # Parse result - MCP returns list of text content (JSON strings)
            if not result or not isinstance(result, list) or len(result) == 0:
                raise ProductInfoRetrievalError("MCP tool returned empty result")
            
            # MCP tool returns list of text content, first element should be JSON
            result_text = result[0] if isinstance(result[0], str) else str(result[0])
            
            # Parse JSON response
            try:
                result_data = json.loads(result_text)
            except json.JSONDecodeError:
                # If not JSON, treat as plain text
                logger.warning("MCP tool result is not JSON, treating as plain text")
                result_data = {"product_information": result_text}
            
            # Extract product_information field
            if isinstance(result_data, dict):
                product_information = result_data.get("product_information", "")
            else:
                # Fallback: use the whole result as product information
                product_information = str(result_data)
            
            if not product_information or not product_information.strip():
                raise ProductInfoRetrievalError(
                    f"No product information found for query: {product_query}"
                )
            
            logger.debug(f"Retrieved product information ({len(product_information)} chars)")
            return product_information
            
        except ProductInfoRetrievalError:
            raise
        except Exception as e:
            logger.error(f"Failed to retrieve product information: {e}", exc_info=True)
            raise ProductInfoRetrievalError(
                f"Failed to retrieve product information: {e}"
            ) from e
    
    def _render_prompt(self, product_information: str) -> str:
        """Render system prompt template with product information.
        
        Args:
            product_information: Retrieved product information to include in prompt
            
        Returns:
            Rendered system prompt string
            
        Raises:
            PromptRenderingError: If prompt rendering fails
        """
        try:
            # Render with only product_information (no user_query in system prompt)
            rendered = self.prompt_template.render({
                "product_information": product_information
            })
            return rendered
        except Exception as e:
            logger.error(f"Failed to render prompt template: {e}", exc_info=True)
            raise PromptRenderingError(f"Failed to render prompt template: {e}") from e
    
    async def _generate_response(self, system_prompt: str, user_query: str) -> str:
        """Generate LLM response using standard messaging format.
        
        Args:
            system_prompt: Rendered system prompt with product information
            user_query: User's product query
            
        Returns:
            Text response from LLM
            
        Raises:
            LLMGenerationError: If LLM call fails or returns no content
        """
        try:
            # Use standard messaging format: system message + user message
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_query}
            ]
            
            # Call LLM (no structured output, no tools)
            response = await self.llm.generate_response(
                messages=messages,
                response_format=None,
                tools=None
            )
            
            # Extract content
            if not response.content:
                raise LLMGenerationError("LLM returned no content")
            
            return response.content
            
        except LLMGenerationError:
            raise
        except Exception as e:
            logger.error(f"Failed to generate LLM response: {e}", exc_info=True)
            raise LLMGenerationError(f"Failed to generate LLM response: {e}") from e

