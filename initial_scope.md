
Initial prototype scope


# E-commerce Assistant

goal: chat backend with an API endpoint to handle customer service inquiries for an e-commerce platform via natural language input.
The system must be capable of managing complex, multi-turn conversations and fulfilling user requests based on defined business policies.


## The Core System

The core of the system must handle the following business logic and policies.
The design should hint at a multi-component architecture with clear separation of concerns.


### Order Cancellation Policy:

○ The system must ask the user for an order ID and validate that it's in the format ORD-XXXX (e.g., ORD-1234).

○ An order can only be canceled if it was placed less than 24 hours ago. 

○ It should interact with a mock API to process the cancellation and inform the user of the result.



clearly separate the business logic from the remaining code in `src/business`

store settings like the cancelation period in the python module `settings.py`

create a function for validating the format of order ids and use it in any pydantic base model to ensure valid order ids.



each order must belong to a user (identified by user id)

for now hardcode the user id (no authentication or input user id)


each order must have an order_date datetime


each order contains products

Assume that order cancelation and return are equal, e.g. if a user asks for returning a product that is equal to canceling the latest order the product 

Simplification: when multiple orders contain the same or similar product, choose the latest order


orders can be identified either directly by the order id or mentioning a single contained product

the agent must ask the user for missing information required for completing the intended actions. reflect this in the prompts.


each order has a state. initially the state is "active". after canceling an order the state must become "canceled"



## Conversational State Management

To support multi-turn conversations, the system must maintain conversational state and context.


session_id is used to maintain conversational context and memory across turns. 


This is crucial for scenarios like:

● Turn 1: A user asks a question about a product (e.g., "Can I return my Bluetooth headphones?").

● Turn 2: The user follows up with, "Alright, cancel the order for that then."

The system should be able to recall the product context ("Bluetooth headphones") from the first turn and use it to execute the request in the second turn.

● the agents must generate structured, predictable outputs


use an in-memory store to persist state keyed by session id.


## Testing Interface

the system should expose a single HTTP endpoint that accepts user messages and returns system responses.


### Endpoint Specification

Endpoint: POST /chat

Example Request Payload:

{ "session_id": "abc123", "message": "I want to cancel my order ORD-4567"

} 

Example Response Payload:

{
"response": "Sure, I can help with that. Let me check if the order is eligible for cancellation.", 
"agent": "OrderCancellationAgent", 
"tool_calls": [ { "tool": "OrderCancellationAPI", "input": { "orderId": "ORD-4567" }, "result": { "status": "cancelled", "refunded": true } } ],
"handover": "OrchestratorAgent → OrderCancellationAgent"
}


## Instructions


- use exlusively Python
- use uv for dependency management
- use FastAPI for the API
- use async implementations wherever possible
- use clear type annotations everywhere
- create a modular inference service for letting the user easily switch to using different LLMs
- use the openai python sdk
- define this OpenAI model configuration in a config file:
{
  "model": "gpt-4o-mini",
  "temperature": 0.2,
  "reasoning": {
    "effort": "low"
  }
}

- create reusable minimal but production grade agent functionality in `/src/agent_base`
- use pydantic for defining the structured output of each agent
- define all structured output schemas in the folder `/src/schemas`
- use the structured output and tool calling support of the OpenAI APIs
- use MCP for all tool calls and mocking all external APIs (e.g. for orders)
- use MCP ressources for the GET like API calls (e.g. order status, order items etc.)
- mock the database state by using global variables which can be modified by calling the MCP endpoints. it is acceptable when the state is lost after restarting the service.
- store all prompts in a single folder `/src/prompts`. include the follow best practices for prompting like versioning etc.
- Do not use any third-party agent libraries; build the agents from scratch.
- Implement logging for key events



## Documentation


Add a detailed README.md that includes:

- explanation of the design choices
- link to the the defined structured output schemas in `/src/schemas`
- documentation how multi turn and state management is handled between agent


## Evaluation Criteria

- Scenario fitness: How well does the solution meet the requirements

- Modularity: Can the code easily be modified? How much effort is needed to add new functionality, e.g. a new kind of ML model to the inference service?

- Code readability and comments: Is the code easily comprehensible?

- maintainability: Is the code well structured? clean interfaces, clear separation of concerns

- Robustness: Does the solution demonstrate reliability and consideration for edge cases?

- best practices

- observability

