Timetracking

06.12:

9:15 repo initialisation
9:30 task comprehension
- rewriting task for coding agent. reducing scope: initial prototype
- moved further todos to backlog
- adding design decision
- order ID validation, pydantic
- missing links: order <> user ID <> products
- unclear: form the examples conversation it seems as if order cancelation and item return are the same. clarification with the domain experts needed. for now assuming they are equal
- MCP for "mocking APIs"
11:30 start ASK requirements clarification phase. created requirements.md
11:40 start PLAN phase
12:40 planned core business logic. starting initial implementation.
- unclear: should the Order ID allow exactly 4 digits?
- testing MCP server with client
14:10 - 14:20 10m break
14:20 planning and implementing LLM interface
- testing OpenAI API access
15:00 planning and implementing custom agent framework
16:10 planning and implementing order cancellation agent
17:15 - 17:20 5m break
17:20 testing and bugfixing order cancellation agent
17:40 - 17:55 15m break
17:55 planning, implementing, testing the API
18:05 end of day

breaks: 30m
time: 8:50h
working time: 8:20h


07.12:

9:15 containerisation: Dockerfile and docker-compose. documentation. testing
10:30 - 10:45 15m break
10:45 separating MCP into component. refactoring codebase
12:10 debugging MCP container connectivity. streamable HTTP transport
13:30 14:20 50m break
14:20 continue debugging MCP server
15:10 introduce order identificaton agent
16:50 - 16:55 5m break
16:55 get product info MCP tool
17:30 - 18:00 30m break
18:00 adding orchestrator agent
18:35 - 19:10 35m break
19:10 refactoring, bugfixing
20:05 - 20:20 15m break
20:20 improving "handover" output argument
22:00 22:30 20m break
22:30 architecture diagram
22:40 23:00 20m break
23:00 preparing submission
0:00 END

time: 14:45h
breaks: 3:10h
working time: 11:35h

END Submission

total time: 19:55h