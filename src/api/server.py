import asyncio
import sys
from mcp.server.fastmcp import FastMCPServer
from src.business.mcp_server import mcp

async def main():
    mcp_server = FastMCPServer(mcp)
    await mcp_server.run_stdio(sys.stdin, sys.stdout)

if __name__ == "__main__":
    asyncio.run(main())
