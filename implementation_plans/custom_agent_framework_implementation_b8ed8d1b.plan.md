---
name: Custom Agent Framework Implementation
overview: Implement a reusable, production-grade custom agent framework in `src/agent_base/` with support for declarative agent specs, structured output, and MCP tool integration, adhering to strict determinism and no-loop constraints.
todos:
  - id: 1-models
    content: Define AgentSpec and Exception classes
    status: pending
  - id: 2-prompts
    content: Implement PromptTemplate system loading from files
    status: pending
  - id: 3-tools
    content: Implement ToolRegistry and real MCP client binding
    status: pending
  - id: 4-state-memory
    content: Implement Session State Management (InMemoryStore)
    status: pending
  - id: 5-agent-core
    content: Implement Agent core execution logic with session history and loop management
    status: pending
  - id: 6-observability
    content: Implement Observability/Logging module
    status: pending
  - id: 7-prompt-files
    content: Create sample prompt files in src/prompts
    status: pending
---

# Custom Agent Framework Implementation Plan

## 1. Foundation & Declarative Models

Create the core data structures to define agents declaratively.

- **`src/agent_base/spec.py`**:
    - Define `AgentSpec` (Pydantic model) containing:
        - `name`: str
        - `description`: str
        - `prompt_template`: Path (Strict type from `pathlib`, pointing to actual template file)
        - `response_model`: Type[BaseModel] (for structured output)
        - `tools`: List[str] (names of tools to enable)
        - `model_config`: Dict (LLM settings)
        - `max_loops`: int (default to standard loop limit, e.g., 5)
- **`src/agent_base/exceptions.py`**:
    - Define `AgentBaseError`, `SchemaError`, `ToolError`, `LLMError`.

## 2. Prompt Engineering System

Implement a safe and reusable prompt template system.

- **`src/agent_base/prompts.py`**:
    - Create `PromptTemplate` class.
    - Support variable substitution (e.g., using `string.Template` or `jinja2`).
    - Methods to render prompt from file path.
    - Validation of required variables.
- **`src/prompts/`**:
    - Store prompt templates here (e.g., `.txt` or `.j2` files).
    - Implement a simple loader in `src/agent_base/utils.py`.

## 3. Tool Integration Layer (MCP Client)

Connect to MCP tools using a proper client implementation.

- **`src/agent_base/tools.py`**:
    - Create `ToolRegistry` to manage available tools.
    - Create `MCPClientBinding` (replacing direct function binding) to interact with the MCP server via standard protocol/interface.
    - Implement method to query MCP server for tool definitions and convert them to OpenAI's JSON schema format.
    - Implement `execute_tool(name, arguments)` by routing calls through the MCP client connection.

## 4. Session & State Management

Handle multi-turn conversation memory

- **`src/state/memory.py`**:
    - Implement `InMemoryStateStore` (Singleton or global dict).
    - Methods: `get_session_history(session_id)`, `append_message(session_id, message)`.
    - Store messages in standard format (User/Assistant/Tool).

## 5. Agent Execution Core

Implement the deterministic execution logic.

- **`src/agent_base/core.py`**:
    - Create `Agent` class initialized with `AgentSpec` and `LLMInterface`.
    - Implement `run(session_id: str, task_input: str) -> AgentResponse`:

        1.  **Context**: Retrieve conversation history from `InMemoryStateStore`.
        2.  **Prepare**: Render system prompt from `prompt_template` file, gather enabled tools via MCP client.
        3.  **Inference**: Call `llm.generate_response` with `tools` and `response_format` + `history`.
        4.  **Strict Validation Enforcement**: Ensure `llm_interface` supports and uses `response_format`.
        5.  **Tool Handling**:

            - Implement standard tool-use loop (while loop).
            - Check against `max_loops`.
            - Execute tool calls via MCP client.
            - Update `InMemoryStateStore` with intermediate tool calls/results.

        1.  **Validation**: Ensure final output matches `response_model`.
        2.  **Return**: Return rich object with `response_data`, `tool_calls` (log), `agent_name` for the API.

## 6. Observability & Logging

Add visibility into the agent's actions.

- **`src/agent_base/instrumentation.py`**:
    - Structured logging setup (using `logging` or `structlog` if available).
    - Log events: `prompt_rendered`, `llm_request`, `tool_call`, `validation_result`.
    - Context manager for tracing execution (correlation IDs).

## 7. Integration & Refactoring

Connect pieces and verify.

- **`src/inference/llm_interface.py`**:
    - Review `generate_response` to ensure it returns enough info.
- **`src/business/mcp_server.py`**:
    - Ensure the server exposes endpoints/interfaces compatible with the new `MCPClientBinding`.

## 8. Testing

- Unit tests for `PromptTemplate`, `ToolRegistry`, and `Agent.run`.
- Integration test with `MockLLM` or `OpenAIClient`.