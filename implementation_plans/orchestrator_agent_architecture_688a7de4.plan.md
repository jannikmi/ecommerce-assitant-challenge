---
name: Orchestrator Agent Architecture
overview: Design and implement an orchestrator agent that classifies user intent and coordinates actions (order cancellation, tracking, product info) via high-level tools that internally enforce correct workflows, including automatic order identification when needed.
todos:
  - id: extend_tool_registry
    content: Extend ToolRegistry to support local (non-MCP) tools with register_local_tool() method and update get_all_tools()/execute_tool() to handle them
    status: pending
  - id: create_orchestrator_tools
    content: Create orchestrator_tools.py with trigger_order_cancellation, get_order_tracking, and get_product_information functions that automatically handle order identification when needed
    status: pending
    dependencies:
      - extend_tool_registry
  - id: create_orchestrator_schemas
    content: Create orchestrator.py schemas with OrchestratorInput (user_id) and OrchestratorResponse (intent, message, action_taken)
    status: pending
  - id: create_orchestrator_prompt
    content: Create orchestrator_agent.txt prompt template focusing on intent classification and user communication (no tool descriptions)
    status: pending
  - id: create_orchestrator_agent
    content: Create orchestrator_agent.py with agent spec, factory function, and tool registration logic
    status: pending
    dependencies:
      - create_orchestrator_tools
      - create_orchestrator_schemas
      - create_orchestrator_prompt
  - id: update_server
    content: Update server.py to use OrchestratorAgent, initialize required agents/services, and register orchestrator tools during startup
    status: pending
    dependencies:
      - create_orchestrator_agent
  - id: add_tests
    content: Add comprehensive tests for orchestrator tools (automatic order identification, error handling) and orchestrator agent (intent classification, tool selection)
    status: pending
    dependencies:
      - create_orchestrator_agent
      - update_server
---

# Orchestrator Agent Architecture

## Overview

Create an orchestrator agent that classifies user intent and coordinates actions through high-level tools. The tools internally enforce correct workflows by automatically handling prerequisites (like order identification), ensuring the system never performs operations without required information.

## Architecture Design

### Key Principle: Workflow Enforcement via Tools

The orchestrator's tools are **workflow coordinators**, not direct MCP wrappers. They guarantee correct behavior by:

1. Automatically calling `OrderIdentificationAgent` when `order_id` is missing
2. Only proceeding to action (cancellation/tracking) after order is identified
3. Handling all error cases gracefully

This ensures the system **cannot** perform order operations without proper identification, regardless of orchestrator decisions.

### Tool Registry Extension

**File**: [`ecommerce-assistant-api/src/assistant_api/agent_base/tools.py`](ecommerce-assistant-api/src/assistant_api/agent_base/tools.py)

Extend `ToolRegistry` to support non-MCP tools (Python functions):

- Add `register_local_tool(name: str, func: Callable, schema: Dict[str, Any])` method
- Store local tools in `_local_tools: Dict[str, Callable]` dictionary
- Update `get_all_tools()` to include local tools in OpenAI format
- Update `execute_tool()` to check local tools before MCP tools
- Local tools must be async functions with proper error handling

### Orchestrator Tools Implementation

**File**: [`ecommerce-assistant-api/src/assistant_api/agents/orchestrator_tools.py`](ecommerce-assistant-api/src/assistant_api/agents/orchestrator_tools.py) (new file)

Create three high-level tools as Python functions:

#### 1. `trigger_order_cancellation`

- **Parameters**: `product_name: str | None`, `order_id: str | None`, `user_id: str`
- **Behavior**:
        - If `order_id` is None, automatically call `OrderIdentificationAgent` with `product_name` or user message
        - If identification fails, return error with clear message
        - If identification succeeds, call `OrderCancellationAgent` with identified `order_id`
        - Return structured result with status and message
- **Guarantee**: Never calls cancellation without valid `order_id`

#### 2. `get_order_tracking`

- **Parameters**: `product_name: str | None`, `order_id: str | None`, `user_id: str`
- **Behavior**:
        - If `order_id` is None, automatically call `OrderIdentificationAgent`
        - If identification fails, return error
        - If identification succeeds, call MCP resource `order-tracking://{user_id}/{order_id}`
        - Return tracking information (estimated delivery, shipping status)
- **Guarantee**: Never calls tracking without valid `order_id`

#### 3. `get_product_information`

- **Parameters**: `product_query: str`
- **Behavior**:
        - Call `RAGService.query(product_query)`
        - Return product information response
- **No prerequisites**: Can be called directly

### Orchestrator Agent

**File**: [`ecommerce-assistant-api/src/assistant_api/agents/orchestrator_agent.py`](ecommerce-assistant-api/src/assistant_api/agents/orchestrator_agent.py) (new file)

Create orchestrator agent that:

- Uses intent classification prompt (no tool descriptions in prompt - tools are self-describing)
- Has access to all three orchestrator tools
- Returns structured output with intent classification and response message
- Handles all user communication

**Schema**: [`ecommerce-assistant-api/src/assistant_api/schemas/orchestrator.py`](ecommerce-assistant-api/src/assistant_api/schemas/orchestrator.py) (new file)

- `OrchestratorResponse`: Contains `intent`, `message`, `action_taken` fields
- `OrchestratorInput`: Contains `user_id` field

### Prompt Template

**File**: [`ecommerce-assistant-api/src/assistant_api/prompts/orchestrator_agent.txt`](ecommerce-assistant-api/src/assistant_api/prompts/orchestrator_agent.txt) (new file)

- Explains orchestrator role: classify intent and coordinate actions
- **No tool descriptions** - tools are self-describing via MCP/ToolRegistry
- Emphasizes natural, helpful communication with users
- Explains when to use each tool based on user intent

### Server Integration

**File**: [`ecommerce-assistant-api/src/assistant_api/server.py`](ecommerce-assistant-api/src/assistant_api/server.py)

Update `/chat` endpoint to:

1. Use `OrchestratorAgent` instead of direct agent routing
2. Pass `user_id` as structured input to orchestrator
3. Orchestrator handles all coordination internally via tools

### Tool Registration Flow

During server startup:

1. Create `OrderIdentificationAgent` and `OrderCancellationAgent` instances (for use by orchestrator tools)
2. Create `RAGService` instance (for product information tool)
3. Create `OrchestratorAgent` with extended `ToolRegistry`
4. Register orchestrator tools as local tools in the registry
5. Start all MCP connections

## Implementation Steps

### 1. Extend ToolRegistry for Local Tools

- Add `_local_tools: Dict[str, Tuple[Callable, Dict[str, Any]]]` storage
- Add `register_local_tool()` method
- Update `get_all_tools()` to merge local tools
- Update `execute_tool()` to check local tools first
- Ensure local tools are async and handle errors properly

### 2. Create Orchestrator Tools Module

- Implement `trigger_order_cancellation()` with automatic order identification
- Implement `get_order_tracking()` with automatic order identification  
- Implement `get_product_information()` using RAGService
- All tools must accept `session_id` for state management
- Tools must handle all error cases and return structured results

### 3. Create Orchestrator Agent

- Create `OrchestratorAgentSpec` with orchestrator tools listed
- Create `create_orchestrator_agent()` factory function
- Register orchestrator tools as local tools in ToolRegistry
- Agent uses intent classification prompt

### 4. Create Orchestrator Schemas

- `OrchestratorInput`: `user_id: str`
- `OrchestratorResponse`: `intent: Literal[...]`, `message: str`, `action_taken: Optional[str]`

### 5. Create Orchestrator Prompt

- Focus on intent classification and user communication
- No tool descriptions (handled automatically)
- Emphasize natural, helpful responses

### 6. Update Server

- Replace current agent routing with `OrchestratorAgent`
- Initialize all agents/services needed by orchestrator tools
- Register orchestrator tools during startup
- Update `/chat` endpoint to use orchestrator

### 7. Add Tests

- Test orchestrator tools handle order identification automatically
- Test orchestrator tools fail gracefully when identification fails
- Test orchestrator agent intent classification
- Test end-to-end workflows via `/chat` endpoint

## Design Decisions

### Why Local Tools Instead of MCP?

- Orchestrator tools need to coordinate multiple agents/services
- They need access to agent instances and RAGService
- They enforce workflow guarantees that can't be expressed in MCP
- MCP tools are for business logic; orchestrator tools are for workflow coordination

### Why Automatic Order Identification?

- Guarantees correct behavior regardless of orchestrator decisions
- Simplifies orchestrator prompt (no need to explain identification workflow)
- Reduces error cases (tools handle prerequisites internally)
- Aligns with user requirement: "system MUST NOT rely on orchestrator making right decisions"

### Tool Execution Flow

```
User Message → OrchestratorAgent
  ↓
Orchestrator classifies intent → Calls appropriate tool
  ↓
Tool checks prerequisites:
  - If order_id missing → Call OrderIdentificationAgent
  - If identification fails → Return error
  - If identification succeeds → Proceed with action
  ↓
Action executed (cancellation/tracking/product info)
  ↓
Result returned to orchestrator → User-facing message
```

## Files to Create/Modify

### New Files

1. `ecommerce-assistant-api/src/assistant_api/agents/orchestrator_tools.py` - Tool implementations
2. `ecommerce-assistant-api/src/assistant_api/agents/orchestrator_agent.py` - Agent implementation
3. `ecommerce-assistant-api/src/assistant_api/schemas/orchestrator.py` - Schemas
4. `ecommerce-assistant-api/src/assistant_api/prompts/orchestrator_agent.txt` - Prompt template

### Modified Files

1. `ecommerce-assistant-api/src/assistant_api/agent_base/tools.py` - Add local tool support
2. `ecommerce-assistant-api/src/assistant_api/server.py` - Use orchestrator agent
3. `ecommerce-assistant-api/tests/agents/test_orchestrator_agent.py` - Tests (new)
4. `ecommerce-assistant-api/tests/api/test_server_e2e.py` - Update for orchestrator

## Testing Strategy

- **Unit Tests**: Test each orchestrator tool independently
        - Test automatic order identification when order_id missing
        - Test error handling when identification fails
        - Test direct execution when order_id provided
- **Integration Tests**: Test orchestrator agent with all tools
        - Test intent classification accuracy
        - Test tool selection based on intent
        - Test multi-turn conversations
- **E2E Tests**: Test via `/chat` endpoint
        - Test order cancellation workflow
        - Test order tracking workflow
        - Test product information workflow
        - Test error cases (missing order, invalid input)

## Guarantees

✅ **Order operations never execute without order_id** - Tools automatically identify orders first

✅ **Correct workflow enforced** - Tools handle prerequisites internally

✅ **No reliance on orchestrator decisions** - System guarantees correct behavior

✅ **Modular and extensible** - Easy to add new orchestrator tools

✅ **Clean separation** - Orchestrator coordinates, tools enforce, agents execute