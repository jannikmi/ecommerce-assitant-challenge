# Agentic E-commerce Assistant

WIP custom Python agentic system to handle customer service inquiries for an e-commerce platform

Disclaimers:
- the current state of the code is NOT production-ready. see `backlog.md` for remaining todos
- the content of this repository has been created with the help of coding agents


## Design Decisions

- no hardcoded business logic in the prompts
- handling the actual business logic must not be left to the probabilistic agent, but rather be handled by deterministic and well-tested code found in `src/business` check the existing code and change it if necessary
- pydantic validators
- using the environs library for ENV variables
- using pydantic BaseSettings: separate BusinessSettings and LLMSettings
- using FastAPI for defining the backend API endpoints
- using pydantic for defining structured outputs
- LLM interface class to switch different models
- usage of AsyncOpenAI from the official openai SDK
- use tool calling and structured output OpenAI API features directly for stability
- single component agent service (not separating the different agents into separate microservices)
- use MCP with mock logic to mock APIs. lifespan to ensure session handling
- implement find_order_by_product with fuzzy matching: use the thefuzz library (formerly fuzzywuzzy) which uses Levenshtein Distance to calculate differences between sequences. improvement in the backlog