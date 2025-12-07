---
name: Order Identification Agent Implementation
overview: Separate order identification functionality from OrderCancellationAgent into a dedicated OrderIdentificationAgent. Implement server-level routing that calls OrderIdentificationAgent first, then OrderCancellationAgent only when an order is successfully identified. Each agent receives only the tools it needs. Create separate test modules and add end-to-end multi-turn tests.
todos: []
---

# Order Identification Agent Implementation Plan

## Overview

Separate order identification functionality from `OrderCancellationAgent` into a new `OrderIdentificationAgent`. Implement server-level routing that ensures `OrderCancellationAgent` is only called when an order has been successfully identified. Each agent will receive only the tools required for its specific task.

## Architecture Changes

### 1. New OrderIdentificationAgent

**File**: `ecommerce-assistant-api/src/assistant_api/agents/order_identification_agent.py`

- **Purpose**: Handles order identification from user input (order IDs or product names)
- **Tools**: Only `find_order_by_product` and MCP resources (`get_order_resource`, `get_user_orders_resource`)
- **Response Schema**: New `OrderIdentificationResponse` with:
  - `status`: "success" (order identified), "needs_info" (needs more info), "error" (identification failed)
  - `message`: User-facing message
  - `order_id`: Identified order ID (if successful)
  - `requires_order_id`: Boolean flag if order ID is needed
  - `requires_product_name`: Boolean flag if product name is needed

**Key Responsibilities**:

- Extract order ID from user input (if provided directly)
- Extract product name from user input (if provided)
- Use `find_order_by_product` tool to find orders by product name
- Use MCP resources to retrieve order details
- Return identified order_id when successful

### 2. Updated OrderCancellationAgent

**File**: `ecommerce-assistant-api/src/assistant_api/agents/order_cancellation_agent.py`

- **Remove**: `find_order_by_product` from tools list (only needs `cancel_order`)
- **Update Prompt**: Remove order identification instructions, focus only on cancellation
- **Update Response Schema**: Remove `requires_order_id` and `requires_product_name` fields (identification handled separately)
- **Accept order_id**: Via prompt variables when called from server routing

### 3. New Response Schema

**File**: `ecommerce-assistant-api/src/assistant_api/schemas/order_identification.py`

```python
class OrderIdentificationResponse(BaseModel):
    status: Literal["success", "needs_info", "error"]
    message: str
    order_id: Optional[str] = None
    requires_order_id: bool = False
    requires_product_name: bool = False
```

### 4. Updated OrderCancellationResponse Schema

**File**: `ecommerce-assistant-api/src/assistant_api/schemas/order_cancellation.py`

- Remove `requires_order_id` and `requires_product_name` fields
- Keep `order_id`, `status`, `message`, `cancellation_result`

### 5. New Prompt Template

**File**: `ecommerce-assistant-api/src/assistant_api/prompts/order_identification_agent.txt`

- Focus on order identification only
- Instructions for extracting order IDs and product names
- Use of `find_order_by_product` tool
- Use of MCP resources for order lookups
- Multi-turn conversation support

### 6. Updated OrderCancellationAgent Prompt

**File**: `ecommerce-assistant-api/src/assistant_api/prompts/order_cancellation_agent.txt`

- Remove order identification instructions
- Focus solely on cancellation workflow
- Assume order_id is provided (via prompt variables or user input)

### 7. Server-Level Routing Logic

**File**: `ecommerce-assistant-api/src/assistant_api/server.py`

**Changes**:

- Initialize both agents in lifespan
- Implement routing logic in `/chat` endpoint:

  1. Call `OrderIdentificationAgent` first
  2. Check response status:

     - If `status == "success"` and `order_id` is present:
       - Call `OrderCancellationAgent` with `order_id` as prompt variable
       - Return cancellation response with handover info
     - If `status == "needs_info"`:
       - Return identification response (ask user for more info)
     - If `status == "error"`:
       - Return error response
- Update `_transform_agent_response` to handle handover information
- Store both agents in `app.state` (e.g., `app.state.identification_agent`, `app.state.cancellation_agent`)

**Handover Format**: `"OrderIdentificationAgent → OrderCancellationAgent"` when both agents are called

### 8. Test Modules

**New File**: `ecommerce-assistant-api/tests/agents/test_order_identification_agent.py`

- Test order ID extraction from user input
- Test product name extraction and `find_order_by_product` tool usage
- Test multi-turn conversations (product mention → identification)
- Test missing information handling
- Test error scenarios (non-existent orders, invalid formats)
- Test MCP resource usage

**Updated File**: `ecommerce-assistant-api/tests/agents/test_order_cancellation_agent.py`

- Remove tests for order identification
- Focus on cancellation-only scenarios
- Test cancellation with pre-identified order_id

**New File**: `ecommerce-assistant-api/tests/integration/test_multi_agent_workflow.py`

- End-to-end tests for complete workflow:
  - Order identification → cancellation (successful flow)
  - Order identification → needs info → cancellation (multi-turn)
  - Order identification error handling
  - Product name → identification → cancellation
  - Multi-turn conversations across both agents

## Implementation Steps

1. **Create OrderIdentificationResponse schema** (`schemas/order_identification.py`)
2. **Update OrderCancellationResponse schema** (remove identification fields)
3. **Create OrderIdentificationAgent prompt template**
4. **Update OrderCancellationAgent prompt template** (remove identification logic)
5. **Create OrderIdentificationAgent** (`agents/order_identification_agent.py`)
6. **Update OrderCancellationAgent** (remove `find_order_by_product` from tools, update spec)
7. **Update server routing logic** (initialize both agents, implement workflow)
8. **Create test module for OrderIdentificationAgent**
9. **Update test module for OrderCancellationAgent** (remove identification tests)
10. **Create end-to-end integration test module**
11. **Run all tests and verify**

## Key Design Decisions

- **State Management**: Order identification state is passed via prompt variables to OrderCancellationAgent (not stored in session state)
- **Tool Separation**: Each agent only receives tools it needs (enforced via AgentSpec.tools filtering)
- **Error Handling**: If identification fails, cancellation agent is never called
- **Multi-turn Support**: Both agents maintain conversation history via session_id
- **Handover Tracking**: Server tracks agent handovers in ChatResponse.handover field

## Files to Create

- `ecommerce-assistant-api/src/assistant_api/agents/order_identification_agent.py`
- `ecommerce-assistant-api/src/assistant_api/schemas/order_identification.py`
- `ecommerce-assistant-api/src/assistant_api/prompts/order_identification_agent.txt`
- `ecommerce-assistant-api/tests/agents/test_order_identification_agent.py`
- `ecommerce-assistant-api/tests/integration/test_multi_agent_workflow.py`

## Files to Modify

- `ecommerce-assistant-api/src/assistant_api/agents/order_cancellation_agent.py`
- `ecommerce-assistant-api/src/assistant_api/schemas/order_cancellation.py`
- `ecommerce-assistant-api/src/assistant_api/prompts/order_cancellation_agent.txt`
- `ecommerce-assistant-api/src/assistant_api/server.py`
- `ecommerce-assistant-api/tests/agents/test_order_cancellation_agent.py`