# Backlog

## Core task


- plan basic testing. development

- containerisation: Dockerfile
- microservice architecture: separating MCP servers, cache to be reused, 
- docker-compose.yml to package and run the solution
- readme: Clear instructions on how to build and run the system

- multi-agent architecture: a primary orchestrator delegates tasks to specialized components. separate MCP clients

    - Order Tracking Policy:
    ○ The system must ask the user for an order ID and validate that it's in the format ORD-XXXX (e.g., ORD-1234).
    ○ It should interact with a mock API to retrieve and provide the order's status and estimated delivery date.

    - Product Information Policy:
    ○ The system must be able to answer frequently asked questions or product-specific queries by retrieving information from a knowledge base.
    ○ implement this with a simple JSON document containing Q&A pairs and string search 
    In the first iteration the RAG agent should return a static answer. Will be implemented later. 
    Keep the knowledge extraction solution simple. Document the prototype stage. Left to be replaced by a proper RAG system later.


- architecture diagram
- improve separation of concerns: pass message history to agent. make agent agnostic of the session cache logic.


## edge cases

- support multiple orders contain the same or similar product. ask the user for selecting one


## Requirements for Production

- retry logic
- staging concept: testing against a real but not production environment
- revisiting the order state transitions. full test coverage. testing all possible transitions. clarifications from the domain experts needed.
- refactor architecture to be scalable
- separate reusable session cache component (redis)
- authenticating a user to obtain user context (ID). currently always assuming a static user id
- connection to actual stateful databases (orders, products, status ...)
- connecting to the actual business processes: order cancellation, refund, shipping...
- unit tests. test coverage
- evaluation. test differen multi turn conversation scenarios. automated scoring LLM as a judge
- guardrailing and evaluation thereof
- full observability



## Code Maturity

- config module for paths
- MCP inspector. For swagger
- pre-commit hooks (linting)
- mypy typechecking (enforced via pre-commit hook)
- CI/CD
- more Docker files
- more architectural diagrams
- Swagger API. from FastAPI
- agent performance metrics
- config file (use e.g. pydantic BaseSettings)
- stability: include instruction to generate schema in prompts?


## Improvements

- support streaming responses
- more capable and intelligent `find_order_by_product` (semantic search, RAG...)
- identifying an order by a giving a rough order time
- identifying an order by multiple products (currently only one supported)
- more advanced Retrieval-Augmented Generation (RAG) system using embeddings. Knowledge base for product knowledge
- support multi-task inputs
- support nested task inputs
- Agent to simulate user interactions. synthetic test generation
- additional creative features