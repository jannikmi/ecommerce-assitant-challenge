"""
MCP Client Binding for Tool Registry

This module provides MCP client connectivity using the OFFICIAL MCP Python SDK.
We use ONLY the official SDK: https://github.com/modelcontextprotocol/python-sdk
"""

import asyncio
import logging
import os
from typing import Dict, Any, List, Optional, Callable, Tuple
from contextlib import AsyncExitStack

# Official MCP Python SDK imports
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from assistant_api.agent_base.exceptions import ToolError

logger = logging.getLogger(__name__)


class MCPClientBinding:
    """
    Binds to an MCP server using streamable HTTP transport.
    
    Provides access to both tools and resources from the MCP server.
    Resources are automatically converted to tools for OpenAI compatibility.
    """
    def __init__(self, server_url: str):
        self.server_url = server_url
        self.session: Optional[ClientSession] = None
        self._exit_stack = AsyncExitStack()
        # Cache for tool and resource mappings
        self._tools_cache: Optional[List[Dict[str, Any]]] = None
        self._resources_cache: Optional[List[Dict[str, Any]]] = None

    async def connect(self):
        """Connects to the MCP server via streamable HTTP transport."""
        try:
            # Create streamable HTTP client transport
            http_transport = await self._exit_stack.enter_async_context(
                streamablehttp_client(self.server_url)
            )
            self.session = await self._exit_stack.enter_async_context(
                ClientSession(http_transport[0], http_transport[1])
            )
            await self.session.initialize()
            logger.info(f"Connected to MCP server at {self.server_url}")
        except Exception as e:
            raise ToolError(f"Failed to connect to MCP server at {self.server_url}: {e}")

    async def close(self):
        """Closes the connection."""
        await self._exit_stack.aclose()
        # Clear caches on disconnect
        self._tools_cache = None
        self._resources_cache = None
        logger.debug(f"Closed connection to MCP server at {self.server_url}")

    async def list_tools(self, use_cache: bool = True) -> List[Dict[str, Any]]:
        """Lists available tools in OpenAI format.
        
        Args:
            use_cache: If True, returns cached tools if available. If False, 
                      refreshes the cache from the server.
        
        Returns:
            List of tool definitions in OpenAI format.
        """
        if not self.session:
            raise ToolError("MCP client not connected")
        
        if use_cache and self._tools_cache is not None:
            return self._tools_cache
        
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
            self._tools_cache = tools
            logger.debug(f"Listed {len(tools)} tools from MCP server")
            return tools
        except Exception as e:
            raise ToolError(f"Failed to list tools: {e}")

    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        """Calls a tool on the MCP server.
        
        Args:
            name: Name of the tool to call.
            arguments: Dictionary of arguments to pass to the tool.
        
        Returns:
            Tool execution result. For text content, returns a list of text strings.
            For structured content, returns the parsed result.
        """
        if not self.session:
            raise ToolError("MCP client not connected")
        
        try:
            result = await self.session.call_tool(name, arguments)
            if result.isError:
                raise ToolError(f"Tool execution failed: {result}")
            
            # Extract text content from result
            # result.content is a list of TextContent or ImageContent objects
            text_contents = [c.text for c in result.content if hasattr(c, "text") and c.text is not None]
            
            # Return single string if one result, list if multiple
            if len(text_contents) == 1:
                return text_contents[0]
            elif len(text_contents) > 1:
                return text_contents
            else:
                # No text content, return empty string or structured result
                return ""
        except Exception as e:
            raise ToolError(f"Failed to call tool {name}: {e}")

    async def list_resources(self, use_cache: bool = True) -> List[Dict[str, Any]]:
        """Lists available resources from the MCP server.
        
        Resources are returned in a format that can be converted to tools
        for OpenAI compatibility.
        
        Args:
            use_cache: If True, returns cached resources if available. If False,
                      refreshes the cache from the server.
        
        Returns:
            List of resource definitions with URI templates and metadata.
        """
        if not self.session:
            raise ToolError("MCP client not connected")
        
        if use_cache and self._resources_cache is not None:
            return self._resources_cache
        
        try:
            result = await self.session.list_resources()
            resources = []
            for resource in result.resources:
                resources.append({
                    "uri": resource.uri,
                    "name": resource.name,
                    "description": resource.description or "",
                    "mimeType": resource.mimeType
                })
            self._resources_cache = resources
            logger.debug(f"Listed {len(resources)} resources from MCP server")
            return resources
        except Exception as e:
            raise ToolError(f"Failed to list resources: {e}")

    async def read_resource(self, uri: str) -> str:
        """Reads a resource from the MCP server by URI.
        
        Args:
            uri: Resource URI (e.g., "orders://user123/ORD-0001").
        
        Returns:
            Resource content as a string (typically JSON).
        """
        if not self.session:
            raise ToolError("MCP client not connected")
        
        try:
            result = await self.session.read_resource(uri)
            # Extract text content from result.contents
            if result.contents:
                text_contents = [c.text for c in result.contents if hasattr(c, "text") and c.text is not None]
                if text_contents:
                    # Return single string if one result, join if multiple
                    if len(text_contents) == 1:
                        return text_contents[0]
                    else:
                        return "\n".join(text_contents)
            return ""
        except Exception as e:
            raise ToolError(f"Failed to read resource {uri}: {e}")

    def _convert_resource_to_tool(self, resource: Dict[str, Any]) -> Dict[str, Any]:
        """Converts an MCP resource to an OpenAI-compatible tool.
        
        This allows resources to be used as tools in OpenAI function calling.
        The tool will call read_resource internally when invoked.
        
        Args:
            resource: Resource definition from list_resources().
        
        Returns:
            Tool definition in OpenAI format.
        """
        # Extract URI template parameters (e.g., "orders://{user_id}/{order_id}")
        uri_template = resource["uri"]
        
        # Parse URI template to extract parameters
        # Format: "scheme://{param1}/{param2}" or "scheme://{param1}"
        import re
        param_pattern = r"\{(\w+)\}"
        params = re.findall(param_pattern, uri_template)
        
        # Create tool schema with better descriptions
        properties = {}
        required = []
        for param in params:
            # Provide better parameter descriptions based on common patterns
            if param == "user_id":
                param_desc = "The user ID that owns the order"
            elif param == "order_id":
                param_desc = "The order ID in format ORD-XXXX (e.g., ORD-0001)"
            else:
                param_desc = f"Parameter {param} for resource URI"
            
            properties[param] = {
                "type": "string",
                "description": param_desc
            }
            required.append(param)
        
        # Generate tool name from resource name or URI template
        # FastMCP uses the function name as resource.name, so we can use it directly
        if resource.get("name"):
            # Resource name from FastMCP is the function name (e.g., "get_order_resource")
            # Convert to a more natural tool name
            name = resource["name"]
            # Remove common prefixes/suffixes
            if name.endswith("_resource"):
                name = name[:-9]  # Remove "_resource" suffix
            if name.startswith("get_"):
                name = name[4:]  # Remove "get_" prefix
            # Convert to snake_case tool name
            tool_name = f"read_{name}"
        else:
            # Extract scheme from URI (e.g., "orders" from "orders://{user_id}")
            scheme = uri_template.split("://")[0]
            # Convert to snake_case and create readable name
            tool_name = f"read_{scheme.replace('-', '_')}_resource"
        
        # Generate description from resource description or create a helpful one
        description = resource.get("description", "")
        if not description:
            # Create helpful description based on URI pattern
            if "order_id" in params and "user_id" in params:
                description = (
                    "Retrieves and validates a specific order by order ID for a given user. "
                    "**CRITICAL: Use this tool whenever the user provides an order ID (format: ORD-XXXX) to verify the order exists and belongs to the user.** "
                    "Returns the full order details including order ID, user ID, order date, status, and products. "
                    "If the order doesn't exist or doesn't belong to the user, returns null/None."
                )
            elif "user_id" in params and len(params) == 1:
                description = (
                    "Retrieves all orders for a given user. "
                    "Use this to find orders when the user doesn't know the order ID or wants to see all their orders."
                )
            else:
                description = f"Read resource from {uri_template}"
        else:
            # Enhance existing description to emphasize validation use case
            if "order_id" in params and "user_id" in params:
                description = (
                    f"{description} "
                    "**IMPORTANT: Use this tool to validate order IDs provided by users. "
                    "Always call this tool when a user mentions an order ID (format: ORD-XXXX) to verify it exists.**"
                )
        
        return {
            "type": "function",
            "function": {
                "name": tool_name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                    "additionalProperties": False
                }
            },
            "_is_resource": True,  # Internal flag to identify resource-based tools
            "_resource_uri_template": uri_template  # Store original URI template
        }

    async def get_all_tools_and_resources(self, use_cache: bool = True) -> List[Dict[str, Any]]:
        """Gets all tools and resources, converting resources to tools for OpenAI compatibility.
        
        Args:
            use_cache: If True, uses cached values if available.
        
        Returns:
            Combined list of tools and resource-based tools in OpenAI format.
        """
        tools = await self.list_tools(use_cache=use_cache)
        resources = await self.list_resources(use_cache=use_cache)
        
        # Convert resources to tools
        resource_tools = [self._convert_resource_to_tool(r) for r in resources]
        
        return tools + resource_tools


class ToolRegistry:
    """
    Registry for managing MCP tool bindings and local tools.
    
    Provides efficient tool execution with caching and proper error handling.
    Supports both tools and resources (converted to tools for OpenAI compatibility),
    as well as local Python functions registered as tools.
    """
    def __init__(self):
        self.bindings: List[MCPClientBinding] = []
        # Cache tool name to binding mapping for efficient lookups
        self._tool_to_binding: Dict[str, MCPClientBinding] = {}
        self._cache_valid = False
        # Local tools: name -> (async_function, schema_dict)
        self._local_tools: Dict[str, Tuple[Callable, Dict[str, Any]]] = {}

    def register_mcp_server(self, server_url: str):
        """Registers an MCP server by URL."""
        binding = MCPClientBinding(server_url)
        self.bindings.append(binding)
        # Invalidate cache when new server is registered
        self._cache_valid = False
    
    def register_local_tool(self, name: str, func: Callable, schema: Dict[str, Any]):
        """Registers a local Python function as a tool.
        
        Local tools are Python functions that can be called directly without MCP.
        They are useful for orchestrator tools that coordinate multiple agents/services.
        
        Args:
            name: Name of the tool (must be unique)
            func: Async function to execute when tool is called
            schema: Tool schema in OpenAI format (dict with "function" key containing
                   "name", "description", and "parameters")
        
        Raises:
            ValueError: If tool name already exists
        """
        if name in self._local_tools:
            raise ValueError(f"Local tool {name} is already registered")
        
        # Validate schema structure
        if "function" not in schema:
            raise ValueError(f"Tool schema for {name} must have 'function' key")
        
        if schema["function"].get("name") != name:
            raise ValueError(f"Tool schema name '{schema['function'].get('name')}' does not match tool name '{name}'")
        
        self._local_tools[name] = (func, schema)
        logger.info(f"Registered local tool: {name}")

    async def start(self):
        """Starts all MCP clients."""
        for binding in self.bindings:
            await binding.connect()
        # Build cache after all connections are established
        await self._refresh_cache()

    async def stop(self):
        """Stops all MCP clients."""
        for binding in self.bindings:
            await binding.close()
        self._tool_to_binding.clear()
        self._cache_valid = False

    async def _refresh_cache(self):
        """Refreshes the tool-to-binding cache."""
        self._tool_to_binding.clear()
        for binding in self.bindings:
            try:
                # Get both tools and resource-based tools
                all_tools = await binding.get_all_tools_and_resources(use_cache=True)
                for tool in all_tools:
                    tool_name = tool["function"]["name"]
                    if tool_name in self._tool_to_binding:
                        logger.warning(
                            f"Tool {tool_name} exists in multiple MCP servers. "
                            f"Using first binding: {self._tool_to_binding[tool_name].server_url}"
                        )
                    else:
                        self._tool_to_binding[tool_name] = binding
            except Exception as e:
                logger.error(f"Failed to cache tools from {binding.server_url}: {e}", exc_info=True)
        self._cache_valid = True
        logger.debug(f"Cached {len(self._tool_to_binding)} tools across {len(self.bindings)} MCP server(s)")

    async def get_all_tools(self) -> List[Dict[str, Any]]:
        """Aggregates all tools and resources from registered servers.
        
        Resources are automatically converted to tools for OpenAI compatibility.
        Local tools (Python functions) are also included.
        Internal metadata fields are removed before returning.
        
        Returns:
            List of all tools (including resource-based tools and local tools) in OpenAI format,
            with internal metadata fields removed.
        """
        if not self._cache_valid:
            await self._refresh_cache()
        
        all_tools = []
        seen_tools = set()
        
        # First, add local tools
        for tool_name, (func, schema) in self._local_tools.items():
            # Create a clean copy of the schema
            clean_tool = {
                "type": schema.get("type", "function"),
                "function": schema["function"].copy()
            }
            all_tools.append(clean_tool)
            seen_tools.add(tool_name)
        
        # Then, add MCP tools and resources
        for binding in self.bindings:
            try:
                tools = await binding.get_all_tools_and_resources(use_cache=True)
                for tool in tools:
                    tool_name = tool["function"]["name"]
                    if tool_name not in seen_tools:
                        # Create a clean copy without internal metadata
                        clean_tool = {
                            "type": tool["type"],
                            "function": tool["function"].copy()
                        }
                        # Preserve internal flags for agent filtering, but don't send to LLM
                        # The agent will filter these out before sending to LLM
                        if tool.get("_is_resource"):
                            clean_tool["_is_resource"] = True
                            clean_tool["_resource_uri_template"] = tool["_resource_uri_template"]
                        all_tools.append(clean_tool)
                        seen_tools.add(tool_name)
            except Exception as e:
                logger.error(f"Failed to get tools from {binding.server_url}: {e}", exc_info=True)
        
        return all_tools

    async def execute_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        """Executes a tool by name, searching through registered servers.
        
        Checks local tools first, then MCP tools.
        Uses cached tool-to-binding mapping for efficient lookups.
        Handles both regular tools and resource-based tools.
        
        Args:
            name: Name of the tool to execute.
            arguments: Dictionary of arguments for the tool.
        
        Returns:
            Tool execution result.
        
        Raises:
            ToolError: If tool is not found or execution fails.
        """
        # Check local tools first
        if name in self._local_tools:
            func, schema = self._local_tools[name]
            try:
                logger.debug(f"Executing local tool: {name}")
                result = await func(**arguments)
                return result
            except Exception as e:
                logger.error(f"Failed to execute local tool {name}: {e}", exc_info=True)
                raise ToolError(f"Failed to execute local tool {name}: {e}")
        
        # Refresh cache if invalid
        if not self._cache_valid:
            await self._refresh_cache()
        
        # Check cache first for efficient lookup
        if name in self._tool_to_binding:
            binding = self._tool_to_binding[name]
            try:
                # Check if this is a resource-based tool
                tools = await binding.get_all_tools_and_resources(use_cache=True)
                tool_def = next((t for t in tools if t["function"]["name"] == name), None)
                
                if tool_def and tool_def.get("_is_resource"):
                    # This is a resource-based tool - construct URI and read resource
                    uri_template = tool_def["_resource_uri_template"]
                    try:
                        # Build URI from arguments
                        uri = uri_template.format(**arguments)
                        logger.debug(f"Reading resource: {uri}")
                        return await binding.read_resource(uri)
                    except KeyError as e:
                        raise ToolError(
                            f"Missing required parameter for resource {name}: {e}. "
                            f"Required parameters: {list(tool_def['function']['parameters']['properties'].keys())}"
                        )
                    except Exception as e:
                        logger.error(f"Failed to read resource {uri_template}: {e}", exc_info=True)
                        raise ToolError(f"Failed to read resource {name}: {e}")
                else:
                    # Regular tool - call directly
                    return await binding.call_tool(name, arguments)
            except Exception as e:
                logger.error(
                    f"Failed to execute tool {name} on {binding.server_url}: {e}",
                    exc_info=True
                )
                raise ToolError(f"Failed to execute tool {name}: {e}")
        
        # Fallback: search all bindings (cache miss or new tool)
        logger.warning(f"Tool {name} not found in cache, searching all bindings...")
        for binding in self.bindings:
            try:
                tools = await binding.get_all_tools_and_resources(use_cache=False)
                tool_def = next((t for t in tools if t["function"]["name"] == name), None)
                
                if tool_def:
                    # Update cache
                    self._tool_to_binding[name] = binding
                    
                    if tool_def.get("_is_resource"):
                        uri_template = tool_def["_resource_uri_template"]
                        try:
                            uri = uri_template.format(**arguments)
                            logger.debug(f"Reading resource: {uri}")
                            return await binding.read_resource(uri)
                        except KeyError as e:
                            raise ToolError(
                                f"Missing required parameter for resource {name}: {e}. "
                                f"Required parameters: {list(tool_def['function']['parameters']['properties'].keys())}"
                            )
                        except Exception as e:
                            logger.error(f"Failed to read resource {uri_template}: {e}", exc_info=True)
                            raise ToolError(f"Failed to read resource {name}: {e}")
                    else:
                        return await binding.call_tool(name, arguments)
            except Exception as e:
                logger.debug(f"Tool {name} not found on {binding.server_url}: {e}")
                continue
        
        raise ToolError(f"Tool {name} not found in any registered MCP server.")

