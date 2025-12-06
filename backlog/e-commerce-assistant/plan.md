# TDD Implementation Plan

## Overview
The solution uses a modular agentic architecture with FastAPI. A central `OrchestratorAgent` routes requests to specialized agents (like `OrderCancellationAgent`) based on conversation history and user intent. State is managed in-memory, keyed by `session_id`, preserving context across turns. Business logic is isolated in a separate layer, accessed via MCP-style tools.

## Phase 1: Core Business Logic & Infrastructure

### NEW: Project Setup (UV & pyproject.toml)
**Purpose**: Initialize project with modern Python tooling and structured dependencies.

**Commands**:
```bash
uv init --app --no-workspace
uv add openai fastapi uvicorn pydantic pydantic-settings fastmcp thefuzz python-Levenshtein httpx
uv add --dev pytest pytest-asyncio
```

### NEW: Business Settings: `src/settings/business.py`
**Purpose**: Configuration for business rules (cancellation windows, etc.).

**Public API**:
```python
from pydantic_settings import BaseSettings

class BusinessSettings(BaseSettings):
    cancellation_window_hours: int = 24
    # ... other business settings
```

### NEW: LLM Settings: `src/settings/llm.py`
**Purpose**: Configuration for AI/LLM models.

**Public API**:
```python
from pydantic_settings import BaseSettings

class LLMSettings(BaseSettings):
    openai_model: str = "gpt-4o-mini"
    openai_temperature: float = 0.2
    reasoning_effort: str = "low"
```

### NEW: Mock Database: `src/business/mock_db.py`
**Purpose**: Simulates a database for Orders and Users.

**Public API**:
```python
from typing import Dict, Optional
from src.schemas.order import Order

# Global state
orders_db: Dict[str, Order] = {}

def get_order(order_id: str) -> Optional[Order]: ...
def update_order_status(order_id: str, status: str) -> Order: ...
def get_orders_by_user(user_id: str) -> list[Order]: ...
def seed_db(): ... # Populate with initial test data
```

### NEW: Business Logic & MCP: `src/business/mcp_server.py`
**Purpose**: Define MCP tools and resources for business logic using `fastmcp`.

**Public API**:
```python
from fastmcp import FastMCP, Context
from src.business import orders
from src.schemas.order import Order

mcp = FastMCP("EcommerceBusinessLogic")

@mcp.tool()
def cancel_order(order_id: str) -> dict: ... 

@mcp.resource("orders://{user_id}/{order_id}")
def get_order_resource(user_id: str, order_id: str) -> str: ...

@mcp.resource("orders://{user_id}")
def get_user_orders_resource(user_id: str) -> str: ...
```

### NEW: Business Logic: `src/business/orders.py`
**Purpose**: Pure business logic (referenced by MCP tools).

**Public API**:
```python
from src.schemas.order import Order
from datetime import datetime

def validate_order_id_format(order_id: str) -> bool: ...
def is_order_cancellable(order: Order, current_time: datetime) -> bool: ...
def cancel_order(order_id: str) -> dict: ... # Returns result dict
def find_order_by_product(user_id: str, product_name: str) -> Optional[Order]: ...
```

**Tests to Write**:
1. `validate_order_id_format`: "ORD-1234" (valid), "1234" (invalid).
2. `is_order_cancellable`: < 24h (True), > 24h (False), already canceled (False).
3. `cancel_order` (MCP Tool): Success path, non-existent order, rule violation.
4. `get_order_resource` (MCP Resource): Returns correct order details string.
5. `find_order_by_product`: Fuzzy match product name to order.

## Phase 2: Agent Framework & Inference

### NEW: LLM Interface: `src/inference/llm_interface.py`
**Purpose**: Abstract base class for LLM providers.

**Public API**:
```python
from abc import ABC, abstractmethod
from pydantic import BaseModel
from typing import Any

class LLMInterface(ABC):
    @abstractmethod
    async def generate_response(
        self, 
        messages: list[dict], 
        response_format: type[BaseModel] | None = None,
        tools: list[dict] | None = None
    ) -> Any: ...
```

### NEW: OpenAI LLM Client: `src/inference/openai_client.py`
**Purpose**: OpenAI implementation of `LLMInterface`.

**Public API**:
```python
from src.inference.llm_interface import LLMInterface
from openai import AsyncOpenAI

class OpenAIClient(LLMInterface):
    def __init__(self, settings: LLMSettings):
        self.client = AsyncOpenAI() # Initialize official OpenAI SDK client
        self.settings = settings

    # Implements generate_response using self.client
    ...
```

**Implementation Notes**:
- Use `client.responses.parse(..., text_format=response_format)` for structured outputs.
- Pass `response_format` to the `text_format` parameter of the SDK method.
- Pass `tools` directly to the `tools` parameter of the SDK method.


### NEW: Base Agent: `src/agent_base/base.py`
**Purpose**: Abstract base class for all agents.

**Public API**:
```python
from abc import ABC, abstractmethod
from src.inference.llm_interface import LLMInterface

class BaseAgent(ABC):
    def __init__(self, llm_client: LLMInterface): ...
    
    @abstractmethod
    async def run(self, context: dict) -> dict: ...
```

### NEW: Schemas: `src/schemas/`
**Purpose**: Pydantic models for Agents and API.
- `chat.py`: Request/Response models.
- `agent.py`: Agent output structures.
- `order.py`: Order/Product models.

**Tests to Write**:
1. LLM Client correctly formats messages and parses structured output (mocked OpenAI).
2. Base Agent structure enforces interface.

## Phase 3: Specific Agents & State

### NEW: State Management: `src/state/session_manager.py`
**Purpose**: Manage conversation history in memory.

**Public API**:
```python
class SessionManager:
    def get_history(self, session_id: str) -> list[dict]: ...
    def add_message(self, session_id: str, role: str, content: str): ...
    def clear_session(self, session_id: str): ...
```

### NEW: Order Cancellation Agent: `src/agents/order_cancellation_agent.py`
**Purpose**: Handles the specific flow of cancelling an order.

**Public API**:
```python
class OrderCancellationAgent(BaseAgent):
    async def run(self, history: list[dict], user_input: str) -> AgentResult: ...
```

### NEW: Orchestrator Agent: `src/agents/orchestrator.py`
**Purpose**: Analyzes intent and delegates to specific agents.

**Public API**:
```python
class OrchestratorAgent(BaseAgent):
    async def run(self, session_id: str, user_message: str) -> ChatResponse: ...
```

**Implementation Notes**:
- Orchestrator uses `LLMInterface` to decide next step.
- Orchestrator calls `OrderCancellationAgent` if intent matches.
- Pass full history to agents to support "that" references.

**Tests to Write**:
1. `SessionManager`: Add/retrieve works correctly.
2. `Orchestrator`: Routes "cancel my order" to CancellationAgent.
3. `CancellationAgent`: Extracts Order ID, calls business logic tool, returns result.
4. Multi-turn context: Mock history with "headphones", send "cancel that", verify agent finds order with headphones.

## Phase 4: API & Integration

### NEW: API: `src/api/main.py`
**Purpose**: FastAPI application entry point.

**Public API**:
```python
from fastapi import FastAPI
app = FastAPI()

@app.post("/chat")
async def chat_endpoint(request: ChatRequest): ...
```

**Tests to Write**:
1. E2E: POST /chat with valid session -> valid response.
2. E2E: Multi-turn conversation flow via API.
3. Error handling: Invalid JSON, server error.

## Execution Checklist

Phase 1:
- [ ] Create `src/settings/business.py`, `src/settings/llm.py` and `src/schemas/order.py`
- [ ] Create `src/business/mock_db.py` with seed data
- [ ] Create `src/business/orders.py` logic
- [ ] Create `src/business/mcp_server.py` with fastmcp
- [ ] Unit tests for business logic and MCP tools

Phase 2:
- [ ] Create `src/inference/llm_interface.py`
- [ ] Create `src/inference/openai_client.py`
- [ ] Create `src/agent_base/base.py`
- [ ] Create schemas in `src/schemas/`
- [ ] Unit tests for LLM client (mocked)

Phase 3:
- [ ] Create `src/state/session_manager.py`
- [ ] Create `src/agents/order_cancellation_agent.py`
- [ ] Create `src/agents/orchestrator.py`
- [ ] Integration tests for Agent flow

Phase 4:
- [ ] Create `src/api/main.py`
- [ ] E2E tests via `TestClient`
- [ ] README.md

