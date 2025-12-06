import asyncio
import sys
from typing import Dict, Any, List, Optional
from contextlib import AsyncExitStack

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from src.agent_base.exceptions import ToolError

class MCPClientBinding:
    """
    Binds to an MCP server using stdio.
    """
    def __init__(self, command: str, args: List[str], env: Optional[Dict[str, str]] = None):
        self.params = StdioServerParameters(command=command, args=args, env=env)
        self.session: Optional[ClientSession] = None
        self._exit_stack = AsyncExitStack()

    async def connect(self):
        """Connects to the MCP server."""
        try:
            stdio_transport = await self._exit_stack.enter_async_context(stdio_client(self.params))
            self.session = await self._exit_stack.enter_async_context(ClientSession(stdio_transport[0], stdio_transport[1]))
            await self.session.initialize()
        except Exception as e:
            raise ToolError(f"Failed to connect to MCP server: {e}")

    async def close(self):
        """Closes the connection."""
        await self._exit_stack.aclose()

    async def list_tools(self) -> List[Dict[str, Any]]:
        """Lists available tools in OpenAI format."""
        if not self.session:
            raise ToolError("MCP client not connected")
        
        try:
            result = await self.session.list_tools()
            tools = []
            for tool in result.tools:
                tools.append({
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.inputSchema
                    }
                })
            return tools
        except Exception as e:
             raise ToolError(f"Failed to list tools: {e}")

    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        """Calls a tool on the MCP server."""
        if not self.session:
            raise ToolError("MCP client not connected")
        
        try:
            result = await self.session.call_tool(name, arguments)
            if result.isError:
                 raise ToolError(f"Tool execution failed: {result}")
            # Assuming result.content is a list of TextContent or ImageContent
            # We'll just return the text content for now
            return [c.text for c in result.content if hasattr(c, "text")]
        except Exception as e:
            raise ToolError(f"Failed to call tool {name}: {e}")


class ToolRegistry:
    """
    Registry for managing MCP tool bindings.
    """
    def __init__(self):
        self.bindings: List[MCPClientBinding] = []

    def register_mcp_server(self, command: str, args: List[str], env: Optional[Dict[str, str]] = None):
        """Registers an MCP server."""
        binding = MCPClientBinding(command, args, env)
        self.bindings.append(binding)

    async def start(self):
        """Starts all MCP clients."""
        for binding in self.bindings:
            await binding.connect()

    async def stop(self):
        """Stops all MCP clients."""
        for binding in self.bindings:
            await binding.close()

    async def get_all_tools(self) -> List[Dict[str, Any]]:
        """Aggregates all tools from registered servers."""
        all_tools = []
        for binding in self.bindings:
            tools = await binding.list_tools()
            all_tools.extend(tools)
        return all_tools

    async def execute_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        """Executes a tool by name, searching through registered servers."""
        # Note: This simple implementation assumes unique tool names across servers.
        for binding in self.bindings:
            try:
                # Check if tool exists on this server
                tools = await binding.list_tools()
                if any(t["function"]["name"] == name for t in tools):
                    return await binding.call_tool(name, arguments)
            except Exception:
                continue
        
        raise ToolError(f"Tool {name} not found in any registered MCP server.")

