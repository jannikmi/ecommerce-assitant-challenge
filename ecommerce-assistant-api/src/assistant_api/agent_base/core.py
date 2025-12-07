import json
import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel
from dataclasses import dataclass, field

from assistant_api.agent_base.spec import AgentSpec
from assistant_api.agent_base.prompts import PromptTemplate
from assistant_api.agent_base.tools import ToolRegistry
from assistant_api.agent_base.exceptions import AgentBaseError, LLMError
from assistant_api.agent_base.instrumentation import trace_execution, AgentLogger
from assistant_api.state.memory import InMemoryStateStore, Message
from assistant_api.inference.llm_interface import LLMInterface, LLMResponse

logger = logging.getLogger(__name__)

@dataclass
class AgentResponse:
    """Standard response from Agent."""
    response_data: BaseModel
    agent_name: str
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    handover: Optional[str] = field(default=None)
    """Agent handover chain (e.g., "OrderIdentificationAgent → OrderCancellationAgent")"""

class Agent:
    """
    Core Agent class responsible for executing tasks.
    """
    def __init__(self, spec: AgentSpec, llm: LLMInterface, tool_registry: ToolRegistry):
        self.spec = spec
        self.llm = llm
        self.tool_registry = tool_registry
        self.prompt_template = PromptTemplate(spec.prompt_template)
        self.state_store = InMemoryStateStore()

    async def run(
        self, 
        session_id: str, 
        task_input: str, 
        structured_input: Optional[BaseModel] = None,
        prompt_variables: Optional[Dict[str, Any]] = None
    ) -> AgentResponse:
        """
        Executes the agent for a given task and session.
        
        Args:
            session_id: Unique identifier for the conversation session
            task_input: The user's message/task input as a string
            structured_input: Optional structured input (Pydantic model) with typed fields
            prompt_variables: Optional dictionary of prompt variables (legacy, use structured_input instead)
            
        Returns:
            AgentResponse with structured output, tool calls, and metadata
        """
        # Merge structured input fields into prompt_variables
        prompt_variables = prompt_variables or {}
        if structured_input is not None:
            # Validate structured input matches expected input_model if specified
            if self.spec.input_model and not isinstance(structured_input, self.spec.input_model):
                raise AgentBaseError(
                    f"Structured input must be instance of {self.spec.input_model.__name__}, "
                    f"got {type(structured_input).__name__}"
                )
            # Extract all fields from structured input and add to prompt_variables
            input_dict = structured_input.model_dump(exclude_none=True)
            prompt_variables.update(input_dict)
        
        with trace_execution(f"agent_run_{self.spec.name}", session_id) as trace_id:
            try:
                # 1. Prepare Context and Tools
                messages = await self._prepare_context(session_id, task_input, prompt_variables)
                tools = await self._prepare_tools()

                # 2. Execution Loop
                loops = 0
                all_tool_calls_log: List[Dict[str, Any]] = []
                
                while loops < self.spec.max_loops:
                    loops += 1
                    AgentLogger.log_event("llm_generation_start", {"loop": loops}, session_id)
                    
                    response: LLMResponse = await self.llm.generate_response(
                        messages=messages,
                        response_format=self.spec.response_model,
                        tools=tools if tools else None,
                        max_tokens=self.spec.model_config.get("max_tokens")
                    )

                    # Handle Tool Calls
                    if response.tool_calls:
                        await self._handle_tool_calls(
                            session_id, messages, response, all_tool_calls_log
                        )
                        continue

                    # Handle Final Structured Output
                    if response.parsed:
                        return self._handle_final_response(
                            session_id, response, all_tool_calls_log
                        )
                    
                    # Fallback validation
                    self._validate_response_content(response)
                    
                    raise LLMError("LLM returned empty response.")

                raise AgentBaseError(f"Max loops ({self.spec.max_loops}) exceeded.")

            except Exception as e:
                AgentLogger.log_error("agent_execution_failed", str(e), session_id)
                raise

    def _validate_and_clean_messages(
        self, 
        messages: List[Dict[str, Any]], 
        session_id: str
    ) -> List[Dict[str, Any]]:
        """Validates and cleans message history to ensure tool call sequences are complete.
        
        OpenAI requires that:
        1. If an assistant message has tool_calls, all tool_call_ids must have corresponding tool messages
        2. Tool messages must immediately follow the assistant message with tool_calls
        3. No other assistant messages can appear between an assistant message with tool_calls and its tool messages
        
        This method removes incomplete or invalid sequences.
        
        Args:
            messages: List of message dictionaries in OpenAI format
            session_id: Session ID for logging
            
        Returns:
            Cleaned list of messages with incomplete or invalid tool call sequences removed
        """
        cleaned: List[Dict[str, Any]] = []
        i = 0
        
        while i < len(messages):
            msg = messages[i]
            
            # Check if this is an assistant message with tool_calls
            if msg.get("role") == "assistant" and msg.get("tool_calls"):
                tool_call_ids = {tc.get("id") for tc in msg.get("tool_calls", []) if tc.get("id")}
                
                # Look ahead to find corresponding tool messages
                # Tool messages MUST immediately follow the assistant message
                j = i + 1
                found_tool_call_ids = set()
                tool_message_count = 0
                
                while j < len(messages):
                    next_msg = messages[j]
                    
                    # Stop if we hit a user message (tool messages can't come after user messages)
                    if next_msg.get("role") == "user":
                        break
                    
                    # If we hit another assistant message, stop immediately
                    # Tool messages must come BEFORE any other assistant message
                    if next_msg.get("role") == "assistant":
                        break
                    
                    # Collect tool_call_ids from tool messages
                    if next_msg.get("role") == "tool":
                        tool_message_count += 1
                        if next_msg.get("tool_call_id"):
                            found_tool_call_ids.add(next_msg.get("tool_call_id"))
                    
                    j += 1
                
                # Check if all tool_call_ids have corresponding tool messages
                missing_ids = tool_call_ids - found_tool_call_ids
                if missing_ids:
                    # Incomplete sequence - remove the assistant message with tool_calls
                    # and any partial tool messages, then continue
                    AgentLogger.log_event(
                        "incomplete_tool_call_sequence_removed",
                        {"missing_tool_call_ids": list(missing_ids), "found_tool_call_ids": list(found_tool_call_ids)},
                        session_id
                    )
                    # Skip this assistant message and its partial tool messages
                    i = j
                    continue
                
                # All tool_call_ids found - add the assistant message and only matching tool messages
                cleaned.append(msg)  # Add assistant message with tool_calls
                i += 1
                # Add only tool messages that match the tool_call_ids from this assistant message
                while i < j:
                    tool_msg = messages[i]
                    if tool_msg.get("role") == "tool" and tool_msg.get("tool_call_id") in tool_call_ids:
                        cleaned.append(tool_msg)
                    else:
                        # Non-matching message (shouldn't happen, but handle gracefully)
                        AgentLogger.log_event(
                            "unexpected_message_in_tool_sequence",
                            {"role": tool_msg.get("role"), "index": i},
                            session_id
                        )
                    i += 1
                continue
            
            # Check if this is a tool message without a preceding assistant message with tool_calls
            # This can happen if the preceding assistant message was removed
            if msg.get("role") == "tool":
                # Check if the previous message in cleaned list is an assistant with tool_calls
                # that includes this tool_call_id
                if cleaned and cleaned[-1].get("role") == "assistant" and cleaned[-1].get("tool_calls"):
                    tool_call_ids_in_prev = {tc.get("id") for tc in cleaned[-1].get("tool_calls", []) if tc.get("id")}
                    if msg.get("tool_call_id") in tool_call_ids_in_prev:
                        # This tool message belongs to the previous assistant message
                        cleaned.append(msg)
                        i += 1
                        continue
                
                # Orphaned tool message - remove it
                AgentLogger.log_event(
                    "orphaned_tool_message_removed",
                    {"tool_call_id": msg.get("tool_call_id")},
                    session_id
                )
                i += 1
                continue
            
            # Message is valid, add it
            cleaned.append(msg)
            i += 1
        
        return cleaned

    async def _prepare_context(
        self, 
        session_id: str, 
        task_input: str, 
        prompt_variables: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Prepares the message history and system prompt."""
        # Render system prompt
        system_prompt_content = self.prompt_template.render(prompt_variables)
        
        # Start with system prompt
        messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt_content}]
        
        # Add existing history from state store
        formatted_history = self.state_store.to_openai_format(session_id)
        
        # Validate and clean message history to remove incomplete tool call sequences
        cleaned_history = self._validate_and_clean_messages(formatted_history, session_id)
        messages.extend(cleaned_history)
        
        # Add current user message and store it
        user_msg = Message(role="user", content=task_input)
        self.state_store.append_message(session_id, user_msg)
        messages.append({"role": "user", "content": task_input})
        
        return messages

    async def _prepare_tools(self) -> List[Dict[str, Any]]:
        """Retrieves enabled tools for the agent.
        
        Includes:
        - Tools explicitly listed in spec.tools
        - All resource-based tools (GET operations, safe to include automatically)
        
        Returns:
            List of tool definitions in OpenAI format, with internal metadata removed.
        """
        all_tools = await self.tool_registry.get_all_tools()
        
        if not self.spec.tools:
            # If no tools specified, include all resource-based tools only
            enabled_tools = [t for t in all_tools if t.get("_is_resource", False)]
        else:
            # Filter regular tools based on spec, but always include resource-based tools
            enabled_tools = []
            spec_tools_set = set(self.spec.tools)
            
            for tool in all_tools:
                tool_name = tool["function"]["name"]
                is_resource = tool.get("_is_resource", False)
                
                # Include if: (1) explicitly in spec.tools, or (2) is a resource-based tool
                if tool_name in spec_tools_set or is_resource:
                    enabled_tools.append(tool)
        
        # Remove internal metadata fields before sending to LLM
        clean_tools = []
        for tool in enabled_tools:
            # Ensure tool has required fields with defaults
            clean_tool = {
                "type": tool.get("type", "function"),  # Default to "function" if missing
                "function": tool.get("function", {})  # Default to empty dict if missing
            }
            # Only add if function is not empty (valid tool)
            if clean_tool["function"]:
                clean_tools.append(clean_tool)
        
        return clean_tools

    async def _handle_tool_calls(
        self,
        session_id: str,
        messages: List[Dict[str, Any]],
        response: LLMResponse,
        all_tool_calls_log: List[Dict[str, Any]]
    ) -> None:
        """Processes tool calls from LLM response, executes them, and updates history."""
        if not response.tool_calls:
            return

        AgentLogger.log_event("tool_calls_generated", {"count": len(response.tool_calls)}, session_id)
        
        # 1. Append Assistant Message with Tool Calls
        # Note: 'content' might be None for tool calls, but we pass it anyway
        self._append_message(
            session_id, messages, 
            role="assistant", 
            content=response.content, 
            tool_calls=response.tool_calls
        )
        
        # 2. Execute Each Tool
        for tool_call in response.tool_calls:
            tc_id = tool_call["id"]
            func_name = tool_call["function"]["name"]
            func_args_str = tool_call["function"]["arguments"]
            
            try:
                func_args = json.loads(func_args_str)
            except json.JSONDecodeError:
                func_args = {} # Or handle error more gracefully

            # Log attempt
            tool_log_entry = {
                "tool": func_name,
                "input": func_args,
                "id": tc_id
            }
            all_tool_calls_log.append(tool_log_entry)
            
            # Execute
            result_str = await self._execute_single_tool(session_id, func_name, func_args, tool_log_entry)
            
            # 3. Append Tool Output Message
            self._append_message(
                session_id, messages,
                role="tool",
                content=result_str,
                tool_call_id=tc_id
            )

    async def _execute_single_tool(
        self, 
        session_id: str, 
        name: str, 
        args: Dict[str, Any], 
        log_entry: Dict[str, Any]
    ) -> str:
        """Executes a single tool and handles errors.
        
        Args:
            session_id: Session ID for logging
            name: Tool name to execute
            args: Tool arguments
            log_entry: Log entry dictionary to update with results/errors
            
        Returns:
            Tool result as string, or user-friendly error message if execution fails
        """
        try:
            result = await self.tool_registry.execute_tool(name, args)
            result_str = str(result)
            log_entry["result"] = result
            return result_str
        except Exception as e:
            # Log full error details internally for debugging
            AgentLogger.log_error("tool_execution_failed", str(e), session_id)
            log_entry["error"] = str(e)
            # Return generic error message to avoid exposing internal error details
            # The LLM will process this and convert it to a user-friendly response
            return "An error occurred while executing the tool. Please try again."

    def _handle_final_response(
        self,
        session_id: str,
        response: LLMResponse,
        tool_calls_log: List[Dict[str, Any]]
    ) -> AgentResponse:
        """Processes the final structured output from the LLM."""
        if not response.parsed:
             raise LLMError("No parsed response available.")

        AgentLogger.log_event("response_parsed_success", {}, session_id)
        
        # Serialize parsed model to JSON for history
        final_content = response.parsed.model_dump_json()
        
        # Store final assistant message (only in state store, messages list is ephemeral for run)
        self.state_store.append_message(session_id, Message(
            role="assistant",
            content=final_content
        ))
        
        return AgentResponse(
            response_data=response.parsed,
            agent_name=self.spec.name,
            tool_calls=tool_calls_log
        )

    def _validate_response_content(self, response: LLMResponse) -> None:
        """Validates that we didn't get unstructured content when expecting structured."""
        if response.content:
            raise LLMError("Received unstructured content when structured output was expected.")

    def _append_message(
        self, 
        session_id: str, 
        messages: List[Dict[str, Any]], 
        role: str, 
        content: Optional[str] = None, 
        tool_calls: Optional[List[Dict[str, Any]]] = None,
        tool_call_id: Optional[str] = None
    ) -> None:
        """Helper to append message to both ephemeral list and persistent state store."""
        # Update ephemeral list for LLM context
        msg_dict: Dict[str, Any] = {"role": role}
        if content is not None:
            msg_dict["content"] = content
        if tool_calls is not None:
            msg_dict["tool_calls"] = tool_calls
        if tool_call_id is not None:
            msg_dict["tool_call_id"] = tool_call_id
            
        messages.append(msg_dict)
        
        # Update persistent state
        self.state_store.append_message(session_id, Message(
            role=role,
            content=content or "",
            tool_calls=tool_calls or [],
            tool_call_id=tool_call_id
        ))

