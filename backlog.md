# Backlog

## Core task


- multi-agent architecture: a primary orchestrator delegates tasks to specialized components. 
    - Order Tracking Policy:
        ○ The system must ask the user for an order ID and validate that it's in the format ORD-XXXX (e.g., ORD-1234).
        ○ It should interact with a mock API to retrieve and provide the order's status and estimated delivery date.
    - Product Information Policy:
        ○ The system must be able to answer frequently asked questions or product-specific queries by retrieving information from a knowledge base.
        ○ implement this with a simple JSON document containing Q&A pairs and string search 
        In the first iteration the RAG agent should return a static answer. Will be implemented later. 
        Keep the knowledge extraction solution simple. Document the prototype stage. Left to be replaced by a proper RAG system later.

- allow answering non product related frequently asked questions
- architecture diagram
- revisit order id validation. test using pydantic validator surfacing any validation error to the user
- revisit core logic and all test cases. verify intended behavior. move mock db content to tests to control exact state management and expected results.


## edge cases


- clarify intended behavior is user specifies both product and order id. which one should have precedence?
- support multiple orders contain the same or similar product. ask the user for selecting one


## Separate Session Cache Component

Recommended: Redis
Fast (sub-millisecond reads)
Built for session/cache data
TTL support for automatic cleanup
Horizontal scaling with Redis Cluster
Simple migration (key-value operations)
Mature async Python support (aioredis)

Create abstract StateStore interface (1-2 hours)
Implement RedisStateStore with async methods (2-3 hours)
Update Agent class with dependency injection (1 hour)
Add configuration and testing (1-2 hours)
Total: 4-6 hours for basic migration

A detailed analysis document is available at:
ecommerce-assistant-api/docs/state_storage_migration_analysis.md


## Requirements for Production

- separate MCP clients for the different agents
- microservice architecture: separate caching service. use redis? required for horizontally scaling the agent service
- separation of concerns: agent_base _prepare_tools(self). move to tool registry
- refactoring architecture. improve separation of concerns: session middleware. pass message history to agent. make agent agnostic of the session cache logic.
- ensure only orders of the user are accessible. guaranteed "client separation"
- ToolRegistry.execute_tool error handling
- simplify generate_response JSON schema additionalProperties handling
- stability: retry logic. use library
- staging concept: testing against a real but not production environment
- revisiting the order state transitions. full test coverage. testing all possible transitions. clarifications from the domain experts needed.
- refactor architecture to be scalable
- separate reusable session cache component (redis)
- authenticating a user to obtain user context (ID). currently always assuming a static user id
- connection to actual stateful databases (orders, products, status ...)
- connecting to the actual business processes: order cancellation, refund, shipping...
- unit tests. test coverage
- evaluation: proper evaluation suite instead of "LLM unit tests". test different multi turn conversation scenarios. automated scoring LLM as a judge
- guardrailing and evaluation thereof
- full observability
- performance monitoring, tests, health checks
- auto-scaling (horizontal), load tests


## Code Maturity

- move the agent logic outside of the server.py
- move MCP tool and resource definition outside the main server config module
- add multiple Makefile files for useful commands (for every component): docker build, running tests, ...
- flexibility: mount and load the settings files from outside the container image. (or use ENV variables)
- improve code quality: follow good practices. Zen of Python, DRY-principle, etc.
- constants instead of "magic strings"
- dedicated prompt versioning
- improved naming, e.g. schemas.mcp_tools is too generic
- config module for paths
- use templating engine/library like Jinja2
- MCP inspector. For swagger
- pre-commit hooks (linting)
- mypy typechecking (enforced via pre-commit hook)
- CI/CD
- more Docker files
- more architectural diagrams
- Swagger API. from FastAPI
- agent performance metrics
- config file (use e.g. pydantic BaseSettings)
- robustness: include instruction to generate schema in prompts?
- Use `typing.Protocol` for structural subtyping instead of ABC
- use FastAPI health endpoint in docker compose healtchecks
- parameterise the orchestrator agent tests. apply the DRY principle



## Agent Capabilities

- letting the agent know about the business rules in order to explain them to the user (e.g. expected order ID format)
- support switching the target order within a session
- support multi-task inputs
- support nested task inputs
- self service functionality: letting the user discover own existing orders
- identifying an order by a giving a rough order time
- identifying an order by multiple products (currently only one supported)


## Improvements

- robustness: implementing workflows deterministically in code (instead of the prompts). reuse for order tracking and order cancelation
- support streaming responses
- more capable and intelligent `find_order_by_product` (semantic search, RAG...)
- Product Information: Retrieval-Augmented Generation (RAG) system using embeddings. Knowledge base for product knowledge
- Agent to simulate user interactions. synthetic test generation
- scalability: consider separating each specialised agent into its own microservice. consider inter agent messaging overhead.
- additional creative features