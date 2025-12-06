06.12:

9:15 repo initialisation
9:30 task comprehension, rewriting task for coding agent. reducing initial scope. created backlog. adding design decision
- order ID validation, pydantic
- missing links: order <> user ID <> products
- unclear: form the examples conversation it seems as if order cancelation and item return are the same. clarification with the domain experts needed. for now assuming they are equal
- MCP for "mocking APIs"

11:30 start ASK requirements clarification phase. created requirements.md
11:40 start PLAN phase
12:40 planned core business logic. starting initial implementation.
- unclear: should the Order ID allow exactly 4 digits?
- testing MCP server with client
14:10 - 14:20 break
14:20 planning and implementing LLM interface
- testing OpenAI API access