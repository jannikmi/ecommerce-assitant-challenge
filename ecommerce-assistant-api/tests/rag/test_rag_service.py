"""Tests for RAG service."""

import json
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from assistant_api.rag.service import RAGService
from assistant_api.rag.exceptions import (
    ProductInfoRetrievalError,
    PromptRenderingError,
    LLMGenerationError,
)
from assistant_api.inference.llm_interface import LLMInterface, LLMResponse
from assistant_api.agent_base.tools import ToolRegistry


class TestRAGService(unittest.IsolatedAsyncioTestCase):
    """Test RAG service with mocked dependencies."""
    
    async def asyncSetUp(self):
        """Set up test fixtures."""
        # Create a temporary prompt template file
        self.prompt_template_path = Path("tests/rag/test_product_prompt.txt")
        self.prompt_template_path.parent.mkdir(parents=True, exist_ok=True)
        self.prompt_template_path.write_text(
            "You are a helpful assistant.\n\n"
            "Product Information:\n{{product_information}}\n\n"
            "Answer the user's question based on the product information above.",
            encoding="utf-8"
        )
        
        # Create mocked dependencies
        self.mock_llm = AsyncMock(spec=LLMInterface)
        self.mock_tool_registry = AsyncMock(spec=ToolRegistry)
        
        # Create RAG service instance
        self.rag_service = RAGService(
            llm=self.mock_llm,
            tool_registry=self.mock_tool_registry,
            prompt_template_path=self.prompt_template_path
        )
    
    async def asyncTearDown(self):
        """Clean up test fixtures."""
        if self.prompt_template_path.exists():
            self.prompt_template_path.unlink()
    
    async def test_query_success(self):
        """Test successful RAG query with mocked dependencies."""
        # Mock product info retrieval
        mock_product_info_response = {
            "product_information": "Wireless Headphones (PROD-A)\nPrice: $99.99\nFeatures: Bluetooth 5.0, Noise cancellation",
            "matched_files": ["PROD-A.txt"],
            "match_scores": [95]
        }
        self.mock_tool_registry.execute_tool.return_value = [
            json.dumps(mock_product_info_response)
        ]
        
        # Mock LLM response
        self.mock_llm.generate_response.return_value = LLMResponse(
            content="The Wireless Headphones (PROD-A) cost $99.99 and feature Bluetooth 5.0 and noise cancellation."
        )
        
        # Execute query
        result = await self.rag_service.query("Tell me about wireless headphones", top_k=3)
        
        # Verify result
        self.assertIn("Wireless Headphones", result)
        self.assertIn("$99.99", result)
        
        # Verify MCP tool was called correctly
        self.mock_tool_registry.execute_tool.assert_called_once_with(
            "get_product_info",
            {"input": {"product_query": "Tell me about wireless headphones", "top_k": 3}}
        )
        
        # Verify LLM was called with correct messages format
        self.mock_llm.generate_response.assert_called_once()
        call_args = self.mock_llm.generate_response.call_args
        messages = call_args.kwargs["messages"]
        
        # Check message format: system + user
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("Wireless Headphones", messages[0]["content"])
        self.assertEqual(messages[1]["role"], "user")
        self.assertEqual(messages[1]["content"], "Tell me about wireless headphones")
        
        # Verify no structured output or tools
        self.assertIsNone(call_args.kwargs.get("response_format"))
        self.assertIsNone(call_args.kwargs.get("tools"))
    
    async def test_query_empty_product_info(self):
        """Test RAG query when no product information is found."""
        # Mock empty product info response
        mock_empty_response = {
            "product_information": "",
            "matched_files": [],
            "match_scores": []
        }
        self.mock_tool_registry.execute_tool.return_value = [
            json.dumps(mock_empty_response)
        ]
        
        # Execute query and expect error
        with self.assertRaises(ProductInfoRetrievalError) as context:
            await self.rag_service.query("nonexistent product", top_k=3)
        
        self.assertIn("No product information found", str(context.exception))
    
    async def test_query_tool_registry_error(self):
        """Test RAG query when MCP tool call fails."""
        # Mock tool registry error
        self.mock_tool_registry.execute_tool.side_effect = Exception("MCP connection failed")
        
        # Execute query and expect error
        with self.assertRaises(ProductInfoRetrievalError) as context:
            await self.rag_service.query("test query", top_k=3)
        
        self.assertIn("Failed to retrieve product information", str(context.exception))
    
    async def test_query_llm_error(self):
        """Test RAG query when LLM call fails."""
        # Mock successful product info retrieval
        mock_product_info_response = {
            "product_information": "Test product info",
            "matched_files": ["PROD-A.txt"],
            "match_scores": [90]
        }
        self.mock_tool_registry.execute_tool.return_value = [
            json.dumps(mock_product_info_response)
        ]
        
        # Mock LLM error
        self.mock_llm.generate_response.side_effect = Exception("LLM API error")
        
        # Execute query and expect error
        with self.assertRaises(LLMGenerationError) as context:
            await self.rag_service.query("test query", top_k=3)
        
        self.assertIn("Failed to generate LLM response", str(context.exception))
    
    async def test_query_llm_no_content(self):
        """Test RAG query when LLM returns no content."""
        # Mock successful product info retrieval
        mock_product_info_response = {
            "product_information": "Test product info",
            "matched_files": ["PROD-A.txt"],
            "match_scores": [90]
        }
        self.mock_tool_registry.execute_tool.return_value = [
            json.dumps(mock_product_info_response)
        ]
        
        # Mock LLM response with no content
        self.mock_llm.generate_response.return_value = LLMResponse(content=None)
        
        # Execute query and expect error
        with self.assertRaises(LLMGenerationError) as context:
            await self.rag_service.query("test query", top_k=3)
        
        self.assertIn("LLM returned no content", str(context.exception))
    
    async def test_query_invalid_json_response(self):
        """Test RAG query when MCP tool returns invalid JSON."""
        # Mock non-JSON response (plain text)
        self.mock_tool_registry.execute_tool.return_value = ["plain text response"]
        
        # Mock LLM response
        self.mock_llm.generate_response.return_value = LLMResponse(
            content="Response based on plain text"
        )
        
        # Should handle gracefully and use plain text as product info
        result = await self.rag_service.query("test query", top_k=3)
        
        self.assertEqual(result, "Response based on plain text")
        
        # Verify LLM was called with plain text in system prompt
        call_args = self.mock_llm.generate_response.call_args
        messages = call_args.kwargs["messages"]
        self.assertIn("plain text response", messages[0]["content"])


class TestRAGServiceSingleCall(unittest.IsolatedAsyncioTestCase):
    """Test RAG service with a single actual RAG call."""
    
    async def asyncSetUp(self):
        """Set up test fixtures."""
        # Create a temporary prompt template file
        self.prompt_template_path = Path("tests/rag/test_product_prompt.txt")
        self.prompt_template_path.parent.mkdir(parents=True, exist_ok=True)
        self.prompt_template_path.write_text(
            "You are a helpful assistant.\n\n"
            "Product Information:\n{{product_information}}\n\n"
            "Answer the user's question based on the product information above.",
            encoding="utf-8"
        )
        
        # Create mocked dependencies
        self.mock_llm = AsyncMock(spec=LLMInterface)
        self.mock_tool_registry = AsyncMock(spec=ToolRegistry)
        
        # Create RAG service instance
        self.rag_service = RAGService(
            llm=self.mock_llm,
            tool_registry=self.mock_tool_registry,
            prompt_template_path=self.prompt_template_path
        )
    
    async def asyncTearDown(self):
        """Clean up test fixtures."""
        if self.prompt_template_path.exists():
            self.prompt_template_path.unlink()
    
    async def test_single_rag_call(self):
        """Test performing a single RAG call end-to-end."""
        # Setup: Mock realistic product info response
        mock_product_info = {
            "product_information": (
                "--- Product: PROD-A.txt (Match Score: 95%) ---\n\n"
                "Wireless Headphones (PROD-A)\n"
                "Price: $99.99\n"
                "Features:\n"
                "- Bluetooth 5.0 connectivity\n"
                "- Active noise cancellation\n"
                "- 30-hour battery life\n"
                "- Comfortable over-ear design\n\n"
            ),
            "matched_files": ["PROD-A.txt"],
            "match_scores": [95]
        }
        self.mock_tool_registry.execute_tool.return_value = [
            json.dumps(mock_product_info)
        ]
        
        # Setup: Mock realistic LLM response
        self.mock_llm.generate_response.return_value = LLMResponse(
            content=(
                "The Wireless Headphones (PROD-A) are priced at $99.99. "
                "They feature Bluetooth 5.0 connectivity, active noise cancellation, "
                "a 30-hour battery life, and a comfortable over-ear design. "
                "These headphones are perfect for music lovers who want high-quality audio "
                "with long-lasting battery performance."
            )
        )
        
        # Execute: Perform RAG query
        user_query = "What are the features of the wireless headphones?"
        result = await self.rag_service.query(user_query, top_k=1)
        
        # Verify: Check result contains expected information
        self.assertIsInstance(result, str)
        self.assertGreater(len(result), 0)
        self.assertIn("Wireless Headphones", result)
        self.assertIn("$99.99", result)
        self.assertIn("Bluetooth", result)
        
        # Verify: MCP tool was called with correct parameters
        self.mock_tool_registry.execute_tool.assert_called_once()
        call_args = self.mock_tool_registry.execute_tool.call_args
        self.assertEqual(call_args[0][0], "get_product_info")
        self.assertEqual(call_args[0][1]["input"]["product_query"], user_query)
        self.assertEqual(call_args[0][1]["input"]["top_k"], 1)
        
        # Verify: LLM was called with proper message structure
        self.mock_llm.generate_response.assert_called_once()
        llm_call_args = self.mock_llm.generate_response.call_args
        messages = llm_call_args.kwargs["messages"]
        
        # Check message structure
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[1]["role"], "user")
        self.assertEqual(messages[1]["content"], user_query)
        
        # Check system prompt contains product information
        system_prompt = messages[0]["content"]
        self.assertIn("Wireless Headphones", system_prompt)
        self.assertIn("$99.99", system_prompt)
        self.assertIn("Bluetooth 5.0", system_prompt)
        
        # Verify: No structured output or tools
        self.assertIsNone(llm_call_args.kwargs.get("response_format"))
        self.assertIsNone(llm_call_args.kwargs.get("tools"))


if __name__ == '__main__':
    unittest.main()

