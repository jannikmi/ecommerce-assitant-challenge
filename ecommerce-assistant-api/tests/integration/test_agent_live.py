import unittest
import os
from pathlib import Path
from typing import Dict, Any
from pydantic import BaseModel, Field, ConfigDict

from assistant_api.agent_base.spec import AgentSpec
from assistant_api.agent_base.core import Agent
from assistant_api.agent_base.tools import ToolRegistry, MCPClientBinding
from assistant_api.inference.openai_client import OpenAIClient
from assistant_api.settings.llm import LLMSettings

# Define a simple output model
class MathResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    
    answer: int = Field(..., description="The answer to the math problem")
    explanation: str = Field(..., description="Short explanation")

class TestAgentIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Skip if no API key
        if not os.getenv("OPENAI_API_KEY"):
            self.skipTest("OPENAI_API_KEY not found")

        # Create a temporary prompt file
        self.prompt_path = Path("tests/integration/test_math_prompt.txt")
        self.prompt_path.write_text(
            "You are a helpful math tutor. You MUST use the available tools to solve math problems. "
            "Do not calculate it yourself. "
            "Output the answer and a short explanation.", 
            encoding="utf-8"
        )

        # Settings
        self.settings = LLMSettings(
            openai_model="gpt-4o-mini",
            openai_temperature=0.0
        )
        
        # Components
        self.llm = OpenAIClient(self.settings)
        self.registry = ToolRegistry()
        
        # We need a real tool. We can mock the MCP binding or spin up a simple one.
        # For simplicity and speed in this integration test, we will monkey-patch 
        # the ToolRegistry to return a local python function as if it was an MCP tool.
        # This verifies the Agent -> LLM -> Tool Call -> Agent loop without needing a separate MCP process.
        
        # Define a mock tool
        self.tool_def = {
            "type": "function",
            "function": {
                "name": "add_numbers",
                "description": "Adds two numbers together",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "a": {"type": "integer"},
                        "b": {"type": "integer"}
                    },
                    "required": ["a", "b"]
                }
            }
        }
        
        async def mock_get_all_tools():
            return [self.tool_def]
            
        async def mock_execute_tool(name, args):
            if name == "add_numbers":
                return str(args["a"] + args["b"])
            return "Error: Tool not found"

        self.registry.get_all_tools = mock_get_all_tools
        self.registry.execute_tool = mock_execute_tool
        
        self.spec = AgentSpec(
            name="MathAgent",
            description="Solves math problems",
            prompt_template=self.prompt_path,
            response_model=MathResponse,
            tools=["add_numbers"]
        )
        
        self.agent = Agent(self.spec, self.llm, self.registry)

    async def asyncTearDown(self):
        if self.prompt_path.exists():
            self.prompt_path.unlink()

    async def test_math_query_with_tool(self):
        """Test a query that requires tool use and structured output."""
        print("\nRunning live OpenAI integration test with Tool Call...")
        
        response = await self.agent.run(
            session_id="integration_test_session_tools",
            task_input="What is 123 + 456?"
        )
        
        print(f"Agent Response: {response.response_data}")
        print(f"Tool Calls: {response.tool_calls}")
        
        # Verify correctness
        self.assertEqual(response.response_data.answer, 579)
        
        # Verify tool was actually called
        tool_was_called = any(tc["tool"] == "add_numbers" for tc in response.tool_calls)
        self.assertTrue(tool_was_called, "The 'add_numbers' tool should have been called")
        
        # Verify tool inputs
        tool_call = next(tc for tc in response.tool_calls if tc["tool"] == "add_numbers")
        self.assertEqual(tool_call["input"]["a"], 123)
        self.assertEqual(tool_call["input"]["b"], 456)
        self.assertEqual(tool_call["result"], "579")

if __name__ == '__main__':
    unittest.main()

