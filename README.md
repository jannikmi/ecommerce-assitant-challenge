# Agentic E-commerce Assistant

WIP custom Python agentic system to handle customer service inquiries for an e-commerce platform

Disclaimers:
- the current state of the code is NOT production-ready. see `backlog.md` for remaining todos
- the content of this repository has been created with the help of coding agents


## Design Decisions

- using pydantic for defining structured outputs
- use tool calling and structured output OpenAI API features directly for stability
- single component agent service (not separating the different agents into separate microservices)