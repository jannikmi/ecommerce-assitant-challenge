import unittest
from unittest.mock import AsyncMock, MagicMock
from pathlib import Path
from pydantic import BaseModel
from typing import Dict, Any

from assistant_api.agent_base.spec import AgentSpec
from assistant_api.agent_base.core import Agent, AgentResponse
from assistant_api.agent_base.tools import ToolRegistry
from assistant_api.inference.llm_interface import LLMInterface, LLMResponse

class MockOutput(BaseModel):
    message: str

class TestAgent(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.spec = AgentSpec(
            name="TestAgent",
            description="A test agent",
            prompt_template=Path("tests/agent_base/test_prompt.txt"),
            response_model=MockOutput,
            tools=["test_tool"]
        )
        
        # Create dummy prompt file
        Path("tests/agent_base/test_prompt.txt").write_text("System Prompt", encoding="utf-8")

        self.mock_llm = AsyncMock(spec=LLMInterface)
        self.mock_registry = AsyncMock(spec=ToolRegistry)
        self.mock_registry.get_all_tools.return_value = [
            {"function": {"name": "test_tool", "parameters": {}}}
        ]
        self.mock_registry.execute_tool.return_value = "Tool Result"

        self.agent = Agent(self.spec, self.mock_llm, self.mock_registry)

    async def asyncTearDown(self):
        if Path("tests/agent_base/test_prompt.txt").exists():
            Path("tests/agent_base/test_prompt.txt").unlink()

    async def test_run_direct_response(self):
        # Setup LLM to return parsed response directly
        self.mock_llm.generate_response.return_value = LLMResponse(
            parsed=MockOutput(message="Success")
        )

        response = await self.agent.run("session_1", "Hello")

        self.assertEqual(response.response_data.message, "Success")
        self.assertEqual(len(response.tool_calls), 0)
        self.mock_llm.generate_response.assert_called_once()

    async def test_run_with_tool_call(self):
        # Setup LLM to return tool call first, then parsed response
        self.mock_llm.generate_response.side_effect = [
            LLMResponse(
                tool_calls=[{
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "test_tool",
                        "arguments": "{}"
                    }
                }],
                content=None
            ),
            LLMResponse(
                parsed=MockOutput(message="After Tool")
            )
        ]

        response = await self.agent.run("session_1", "Do something")

        self.assertEqual(response.response_data.message, "After Tool")
        self.assertEqual(len(response.tool_calls), 1)
        self.assertEqual(response.tool_calls[0]["tool"], "test_tool")
        self.assertEqual(response.tool_calls[0]["result"], "Tool Result")
        
        # Verify tool was executed
        self.mock_registry.execute_tool.assert_called_with("test_tool", {})

if __name__ == '__main__':
    unittest.main()

