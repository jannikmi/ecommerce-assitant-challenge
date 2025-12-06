---
name: OrderCancellationAgent Implementation
overview: Create a concrete OrderCancellationAgent that handles order cancellation requests with validation, multi-turn conversation support, and integration with MCP tools for business logic operations.
todos:
  - id: create-response-schema
    content: Create OrderCancellationResponse Pydantic model in src/schemas/order_cancellation.py with status, message, order_id, and flags for missing information
    status: completed
  - id: create-prompt-template
    content: Create system prompt template in src/prompts/order_cancellation_agent.txt with business rules, tool usage instructions, and versioning
    status: completed
  - id: create-agent-module
    content: Create src/agents/order_cancellation_agent.py with AgentSpec definition and factory function to instantiate the agent
    status: completed
  - id: add-package-init
    content: Create src/agents/__init__.py to export the agent factory and spec
    status: completed
---

# OrderCancellationAgent Implementation Plan

## Overview

Implement a concrete `OrderCancellationAgent` that handles order cancellation requests. **CRITICAL**: The agent's role is ONLY to understand user intent, extract information from natural language, call deterministic business logic tools, and communicate results. ALL business logic decisions (validation, eligibility checks, state changes) must happen in `src/business/orders.py`, NOT in the agent.

## Critical Architecture Principles

**Agent Responsibilities (Probabilistic)**:

- Extract order ID or product name from user input
- Determine if information is missing and ask the user
- Format user-friendly responses
- Call MCP tools in the correct sequence
- **MUST be independent from BusinessSettings** - no direct dependency

**Business Logic Responsibilities (Deterministic)**:

- Validate order ID format (ORD-XXXX) - via Pydantic in Order schema
- Check if order exists
- Check if order is cancellable (status, time window)
- Find orders by product name (fuzzy matching)
- Execute order cancellation and update state
- Return structured error/success results with verbose messages including cancellation window hours

The agent MUST NOT:

- Validate order ID format itself
- Check cancellation eligibility itself
- Make business rule decisions
- Perform fuzzy matching for products
- Depend on BusinessSettings
- Include tool descriptions in prompts (handled automatically by MCP docstrings)

## Components to Create

### 1. Add MCP Tool for Product-Based Order Lookup: `src/business/mcp_server.py`

**CRITICAL**: Add a new MCP tool to expose the existing `find_order_by_product` function:

- **`find_order_by_product` tool**: Takes `user_id` and `product_name`, returns the matching Order or None
- This tool wraps the deterministic business logic in `src/business/orders.py`
- Add corresponding input schema in `src/schemas/mcp_tools.py`: `FindOrderByProductInput`

The agent will use this tool instead of trying to find orders itself.

### 2. Structured Output Schema: `src/schemas/order_cancellation.py`

Create Pydantic models for the agent's structured output:

- **`OrderCancellationResponse`**: Main response model with fields:
  - `status`: Enum or str ("success", "error", "needs_info")
  - `message`: str - User-facing message
  - `order_id`: Optional[str] - The order ID being processed (if known)
  - `requires_order_id`: bool - Whether the agent needs the user to provide an order ID
  - `requires_product_name`: bool - Whether the agent needs a product name to identify the order
  - `cancellation_result`: Optional[dict] - Result from the cancellation tool call (if executed)

The schema should use clear field descriptions to guide the LLM's structured output generation.

### 3. Prompt Template: `src/prompts/order_cancellation_agent.txt`

Create a system prompt template that:

- Explains the agent's role as an order cancellation assistant
- **CRITICAL**: Emphasizes that the agent must use tools for ALL business logic decisions:
  - Use `find_order_by_product` tool to find orders by product name (don't try to match yourself)
  - Use `cancel_order` tool to validate and cancel orders (the tool handles all validation)
  - Trust the tool results - if a tool returns an error, communicate that to the user
- Documents what the tools do (not the business rules themselves):
  - `cancel_order`: Validates order ID format, checks eligibility, cancels order
  - `find_order_by_product`: Finds orders containing a product name (fuzzy matching)
  - MCP resources for retrieving order details
- Instructs the agent to:
  - Extract order ID or product name from user input
  - Ask for missing information (order ID or product name) when needed
  - Call tools in sequence: first find order (if needed), then cancel
  - Provide clear, helpful responses based on tool results
  - Never make business logic decisions - always use tools
- Includes versioning information (e.g., "v1.0") following best practices
- Uses template variables for dynamic content (e.g., cancellation window hours from settings for informational purposes only)

### 3. Agent Implementation: `src/agents/order_cancellation_agent.py`

Create the agent module that:

- Defines the `OrderCancellationAgentSpec` using `AgentSpec`:
  - `name`: "OrderCancellationAgent"
  - `description`: "Handles order cancellation requests"
  - `prompt_template`: Path to the prompt template file
  - `response_model`: `OrderCancellationResponse`
  - `tools`: List containing `["cancel_order"]` and potentially MCP resources for order lookup
  - `model_config`: From LLMSettings (model, temperature, reasoning_effort)
  - `max_loops`: 5 (default)
- Provides a factory function `create_order_cancellation_agent()` that:
  - Takes `LLMInterface` and `ToolRegistry` as dependencies
  - Loads `LLMSettings` and `BusinessSettings`
  - Creates and returns an `Agent` instance with the spec
- Exports the agent spec and factory function for use by orchestrator/API

### 4. MCP Tool Integration

Ensure the agent can use:

- **Tool**: `cancel_order` - Already exists in `src/business/mcp_server.py`
- **Resources**: Consider if the agent needs direct access to MCP resources for order lookup, or if it should use tools that wrap resource access

Note: The agent will use the existing MCP server via `ToolRegistry`. The registry should be configured to connect to the business logic MCP server.

### 5. User ID Handling

Since user ID is hardcoded per task requirements:

- Add a constant or setting for the default user ID (e.g., `DEFAULT_USER_ID = "user123"`)
- The agent should use this when querying orders by user
- Consider passing user_id as a prompt variable or context

## Implementation Details

### Order Identification Flow

1. **Direct Order ID**: User provides "ORD-XXXX" → Validate format → Check eligibility → Cancel
2. **Product Name**: User mentions product → Use `find_order_by_product` logic (via MCP resource or tool) → Get latest matching order → Validate → Cancel
3. **Missing Info**: User says "cancel my order" without details → Agent asks for order ID or product name

### Multi-turn Conversation Support

- The agent leverages `InMemoryStateStore` (already integrated in base `Agent` class)
- Conversation history is automatically maintained via `session_id`
- The agent can reference previous turns (e.g., "that order" referring to a product mentioned earlier)

### Error Handling

The agent should handle:

- Invalid order ID format (caught by Pydantic validation in tool calls)
- Order not found
- Order not cancellable (too old, wrong status)
- Missing required information (order ID or product name)

## File Structure

```
src/
  schemas/
    order_cancellation.py          # NEW: Response schema
  prompts/
    order_cancellation_agent.txt   # NEW: System prompt template
  agents/
    __init__.py                    # NEW: Package init
    order_cancellation_agent.py    # NEW: Agent spec and factory
```

## Testing Considerations

- Unit tests for the response schema validation
- Integration tests for the agent with mocked MCP tools
- Test scenarios:
  - Successful cancellation with order ID
  - Successful cancellation with product name
  - Request for missing order ID
  - Request for missing product name
  - Invalid order ID format
  - Order too old to cancel
  - Order already cancelled
  - Multi-turn: "I want to return my headphones" → "Cancel that order"

## Dependencies

- Uses existing: `Agent`, `AgentSpec`, `LLMInterface`, `ToolRegistry`, `InMemoryStateStore`
- Uses existing: `BusinessSettings`, `LLMSettings`
- Uses existing: MCP tools from `src/business/mcp_server.py`
- Uses existing: Order schemas from `src/schemas/order.py`

## Configuration

- Prompt template should reference `cancellation_window_hours` from `BusinessSettings`
- Agent uses LLM configuration from `LLMSettings`
- Default user ID should be configurable (hardcoded for now per requirements)