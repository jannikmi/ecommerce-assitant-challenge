## REQUIREMENTS SUMMARY

### Project Context:
- The project aims to build a chat backend with an API endpoint to handle customer service inquiries for an e-commerce platform via natural language input.
- The system must manage complex, multi-turn conversations and fulfill user requests based on defined business policies.

### What We're Building:
- Purpose: To provide a natural language interface for customer service interactions, automating responses and actions based on e-commerce business logic.
- Functionality: The core system will handle order cancellation, manage conversational state across multiple turns, and expose a single HTTP endpoint for chat interactions.
- Scope: Includes business logic for order cancellation (validation, processing via mock API, state updates), conversational state management using `session_id`, and a FastAPI-based HTTP endpoint. It explicitly excludes authentication for now, with a hardcoded user ID.

### Key Requirements:
- Order Cancellation Policy:
    - Must ask for an order ID in `ORD-XXXX` format and validate it.
    - An order can only be canceled if placed less than 24 hours ago.
    - Must interact with a mock API for cancellation and inform the user.
    - Order cancellation is equivalent to product return for the latest order.
    - Orders can be identified by ID or a single contained product.
    - The agent must ask for missing information.
    - Order state changes from "active" to "canceled" after cancellation.
- Conversational State Management:
    - Must maintain conversational state and context using `session_id` for multi-turn conversations.
    - Use an in-memory store for state persistence keyed by `session_id`.
    - Agents must generate structured, predictable outputs.
- API Endpoint:
    - A single POST `/chat` endpoint accepting `session_id` and `message`.
    - Returns structured responses including `response`, `agent`, `tool_calls`, and `handover`.
- Technical Constraints:
    - Exclusively Python, FastAPI, and async implementations.
    - Clear type annotations everywhere.
    - Modular inference service for different LLMs.
    - OpenAI Python SDK with specified config (`gpt-4o-mini`, `temperature: 0.2`).
    - Reusable agent functionality in `/src/agent_base`.
    - Pydantic for structured agent output schemas in `/src/schemas`.
    - Structured output and tool calling support of OpenAI APIs.
    - MCP for tool calls and mocking external APIs.
    - MCP resources for GET-like API calls.
    - Mock database state using global variables (state lost on service restart is acceptable).
    - All prompts in `/src/prompts` with best practices (e.g., versioning).
    - No third-party agent libraries; build from scratch.
    - Logging for key events.
- Documentation: Detailed `README.md` explaining design choices, linking schemas, and documenting multi-turn/state management.

### Success Criteria:
- The system effectively handles order cancellation requests, validating order IDs and cancellation eligibility.
- It maintains conversational context across multiple turns, allowing for follow-up questions and actions.
- The `/chat` API endpoint functions as specified, returning structured responses.
- All technical and architectural requirements (Python, FastAPI, type annotations, modularity, OpenAI SDK usage, Pydantic schemas, MCP, logging) are met.
- The `README.md` is comprehensive and addresses all documentation requirements.
- The solution demonstrates modularity, readability, maintainability, robustness, and adherence to best practices.

### Ready for Planning: YES ✓
