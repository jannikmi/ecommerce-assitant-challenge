#!/usr/bin/env python3
"""Helper script to print the entire sequence of actions for a multi-turn conversation.

This script can either:
1. Trace an existing conversation from the state store
2. Create a new session, perform multi-turn interactions, then trace it

The script accesses the in-memory state store and displays:
- User messages
- Assistant messages (with tool calls if any)
- Tool call results
- Timestamps
- Turn numbers

⚠️  IMPORTANT NOTE: The state store is in-memory and process-specific. This script
   can only access state from the same Python process. If the server is running in
   a separate process, you'll need to run this script in the same process context
   (e.g., via a debugger or by adding an endpoint to export state).

Usage:
    uv run python scripts/trace_conversation.py <session_id>
    uv run python scripts/trace_conversation.py --list
    uv run python scripts/trace_conversation.py --interact [--session-id SESSION_ID]
    
Examples:
    uv run python scripts/trace_conversation.py e2e_multi_turn_workflow
    uv run python scripts/trace_conversation.py --list
    uv run python scripts/trace_conversation.py --interact
"""

import sys
import json
import argparse
import asyncio
import os
import uuid
import time
import subprocess
from datetime import datetime
from typing import Any
from pathlib import Path
from environs import Env
from httpx import AsyncClient, ASGITransport
import httpx

# Load .env file from project root if it exists
_project_root = Path(__file__).parent.parent.parent
_env_file = _project_root / ".env"
env = Env()
if _env_file.exists():
    env.read_env(_env_file)

# Add src to path to import modules
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from assistant_api.state.memory import InMemoryStateStore, Message
from assistant_api.server import app, lifespan, chat_endpoint
from assistant_api.schemas.api import ChatRequest


def format_timestamp(timestamp: datetime) -> str:
    """Format datetime timestamp for display.
    
    Args:
        timestamp: Datetime object to format
        
    Returns:
        Formatted timestamp string
    """
    return timestamp.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def format_tool_calls(tool_calls: list[dict[str, Any]]) -> str:
    """Format tool calls for display.
    
    Args:
        tool_calls: List of tool call dictionaries
        
    Returns:
        Formatted string representation of tool calls
    """
    if not tool_calls:
        return ""
    
    formatted = []
    for tc in tool_calls:
        func_name = tc.get("function", {}).get("name", "unknown")
        func_args = tc.get("function", {}).get("arguments", "{}")
        try:
            args_dict = json.loads(func_args)
            args_str = json.dumps(args_dict, indent=2)
        except (json.JSONDecodeError, TypeError):
            args_str = func_args
        
        formatted.append(f"    Tool: {func_name}\n    Args: {args_str}")
    
    return "\n".join(formatted)


def format_tool_result(content: str) -> str:
    """Format tool result content for display.
    
    Args:
        content: Tool result content string
        
    Returns:
        Formatted string (truncated if too long)
    """
    max_length = 200
    if len(content) > max_length:
        return content[:max_length] + "... (truncated)"
    return content


def print_conversation_trace(session_id: str) -> None:
    """Print the entire conversation trace for a given session.
    
    Args:
        session_id: Session ID to trace
    """
    state_store = InMemoryStateStore()
    history = state_store.get_session_history(session_id)
    
    if not history:
        print(f"❌ No conversation found for session_id: {session_id}")
        print()
        list_all_sessions()
        return
    
    print(f"Conversation Trace for Session: {session_id}")
    print("=" * 80)
    print()
    
    turn_number = 1
    for i, msg in enumerate(history):
        # Determine if this is a new turn (user message starts a turn)
        if msg.role == "user":
            if turn_number > 1:
                print()  # Blank line between turns
            print(f"Turn {turn_number}")
            print("-" * 80)
            turn_number += 1
        
        # Print message header
        timestamp_str = format_timestamp(msg.timestamp)
        role_display = msg.role.upper()
        print(f"[{timestamp_str}] {role_display}:")
        
        # Print message content
        if msg.content:
            # Indent content for readability
            for line in msg.content.split("\n"):
                print(f"  {line}")
        
        # Print tool calls if present
        if msg.tool_calls:
            print("  Tool Calls:")
            tool_calls_str = format_tool_calls(msg.tool_calls)
            for line in tool_calls_str.split("\n"):
                print(f"  {line}")
        
        # Print tool result if this is a tool result message
        if msg.role == "tool" and msg.content:
            print("  Tool Result:")
            result_str = format_tool_result(msg.content)
            for line in result_str.split("\n"):
                print(f"  {line}")
        
        print()
    
    print("=" * 80)


def list_all_sessions() -> None:
    """List all available sessions in the state store."""
    state_store = InMemoryStateStore()
    sessions = state_store.list_sessions()
    
    print("Available sessions:")
    if not sessions:
        print("  (no sessions found)")
    else:
        for session_id in sorted(sessions):
            history = state_store.get_session_history(session_id)
            message_count = len(history)
            print(f"  {session_id} ({message_count} messages)")


def _check_api_key() -> None:
    """Check if OpenAI API key is set.
    
    Raises:
        SystemExit: If OPENAI_API_KEY is not set
    """
    api_key = os.getenv("OPENAI_API_KEY") or env.str("OPENAI_API_KEY", default=None)
    if not api_key:
        print("❌ Error: OPENAI_API_KEY is not set")
        print()
        print("Please set the OPENAI_API_KEY in one of these ways:")
        print()
        print("1. Environment variable:")
        print("   export OPENAI_API_KEY=your_api_key_here")
        print()
        print("2. Create a .env file in the project root:")
        print("   OPENAI_API_KEY=your_api_key_here")
        print()
        print(f"   (Looking for .env at: {_env_file})")
        print()
        sys.exit(1)


def _check_mcp_server(port: int = 3000, timeout: int = 5) -> bool:
    """Check if MCP server is running by testing the health endpoint.
    
    Args:
        port: Port the MCP server should be running on
        timeout: Timeout for health check in seconds
        
    Returns:
        True if server is responding, False otherwise
    """
    try:
        url = f"http://localhost:{port}/health"
        response = httpx.get(url, timeout=timeout)
        return response.status_code == 200
    except Exception:
        return False


def _start_mcp_server(port: int = 3000) -> subprocess.Popen:
    """Start the MCP server by running `make run` in the MCP component directory.
    
    Args:
        port: Port the MCP server should run on
        
    Returns:
        subprocess.Popen: Process object for the MCP server
    """
    mcp_dir = _project_root / "ecommerce-business-mcp"
    
    # Prepare environment - unset VIRTUAL_ENV to avoid conflicts
    # The MCP component's make run will use its own uv environment
    mcp_env = os.environ.copy()
    if "VIRTUAL_ENV" in mcp_env:
        del mcp_env["VIRTUAL_ENV"]
    
    # Set PYTHONPATH to include src and shared directories
    # The shared directory is at the project root level
    pythonpath_parts = [
        str(mcp_dir / "src"),  # For business_mcp module
        str(_project_root / "shared"),  # For shared.schemas
        str(_project_root),  # Root for any other imports
    ]
    existing_pythonpath = mcp_env.get("PYTHONPATH", "")
    if existing_pythonpath:
        pythonpath_parts.append(existing_pythonpath)
    mcp_env["PYTHONPATH"] = ":".join(pythonpath_parts)
    
    # Set MCP port if not already set
    if "MCP_PORT" not in mcp_env:
        mcp_env["MCP_PORT"] = str(port)
    if "MCP_HOST" not in mcp_env:
        mcp_env["MCP_HOST"] = "0.0.0.0"
    
    # Start MCP server using make run
    # Note: We capture both stdout and stderr to see all output
    process = subprocess.Popen(
        ["make", "run"],
        cwd=str(mcp_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,  # Capture stderr separately to see errors
        text=True,
        bufsize=1,
        env=mcp_env
    )
    
    return process


def _wait_for_mcp_server(process: subprocess.Popen, port: int = 3000, timeout: int = 30) -> tuple[bool, str]:
    """Wait for MCP server to be ready by checking health endpoint.
    
    Args:
        process: MCP server process
        port: Port the MCP server should be running on
        timeout: Maximum time to wait in seconds
        
    Returns:
        Tuple of (is_ready, error_output) - error_output contains logs if failed
    """
    start_time = time.time()
    error_output = ""
    
    while time.time() - start_time < timeout:
        # Check if process died
        if process.poll() is not None:
            # Process terminated, get output
            try:
                stdout, stderr = process.communicate(timeout=1)
                error_output = ""
                if stdout:
                    error_output += stdout
                if stderr:
                    if error_output:
                        error_output += "\n"
                    error_output += f"STDERR: {stderr}"
                if not error_output:
                    error_output = "Process terminated with no output"
            except subprocess.TimeoutExpired:
                error_output = "Process terminated but couldn't read output"
            return False, error_output
        
        # Check health endpoint
        if _check_mcp_server(port, timeout=2):
            return True, ""
        
        # Read any available output (non-blocking)
        try:
            if process.stdout and process.stdout.readable():
                import select
                if select.select([process.stdout], [], [], 0)[0]:
                    line = process.stdout.readline()
                    if line:
                        error_output += line
        except Exception:
            pass  # Ignore read errors
        
        time.sleep(0.5)
    
    # Timeout
    if process.poll() is None:
        return False, "Timeout waiting for MCP server (process still running)"
    else:
        try:
            stdout, stderr = process.communicate(timeout=1)
            error_output = ""
            if stdout:
                error_output = stdout
            if stderr:
                if error_output:
                    error_output += "\n"
                error_output += f"STDERR: {stderr}"
            if not error_output:
                error_output = "Process terminated"
        except subprocess.TimeoutExpired:
            error_output = "Process terminated"
        return False, error_output


def _stop_mcp_server(process: subprocess.Popen) -> None:
    """Stop the MCP server process.
    
    Args:
        process: Process object for the MCP server
    """
    try:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    except Exception as e:
        print(f"  ⚠️  Warning stopping MCP server: {e}")


def _find_mcp_server_process(port: int = 3000) -> int | None:
    """Find the PID of a process using the MCP server port.
    
    Args:
        port: Port to check
        
    Returns:
        Process ID if found, None otherwise
    """
    try:
        import psutil
        for proc in psutil.process_iter(['pid', 'name', 'connections']):
            try:
                connections = proc.info['connections']
                if connections:
                    for conn in connections:
                        if conn.laddr.port == port:
                            return proc.info['pid']
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
                continue
    except ImportError:
        # psutil not available, try using lsof
        try:
            result = subprocess.run(
                ["lsof", "-ti", f":{port}"],
                capture_output=True,
                text=True,
                timeout=2
            )
            if result.returncode == 0 and result.stdout.strip():
                return int(result.stdout.strip().split('\n')[0])
        except Exception:
            pass
    return None


def _kill_mcp_server_process(port: int = 3000) -> None:
    """Kill any process using the MCP server port.
    
    Args:
        port: Port to check
    """
    pid = _find_mcp_server_process(port)
    if pid:
        try:
            os.kill(pid, 15)  # SIGTERM
            time.sleep(1)
            # If still running, force kill
            try:
                os.kill(pid, 0)  # Check if still exists
                os.kill(pid, 9)  # SIGKILL
            except ProcessLookupError:
                pass  # Already dead
        except (ProcessLookupError, PermissionError):
            pass  # Process already gone or can't kill


def _ensure_mcp_server_running(port: int = 3000) -> subprocess.Popen:
    """Ensure MCP server is running, start it if needed.
    
    Always starts a fresh instance to avoid conflicts.
    
    Args:
        port: Port the MCP server should be running on
        
    Returns:
        subprocess.Popen: Process object for the MCP server
        
    Raises:
        SystemExit: If MCP server fails to start
    """
    # Kill any existing MCP server on this port to avoid conflicts
    if _check_mcp_server(port):
        print("  Stopping existing MCP server...")
        _kill_mcp_server_process(port)
        time.sleep(1)  # Give it time to stop
    
    # Start the server
    print("  Starting MCP server...")
    process = _start_mcp_server(port)
    
    # Wait for it to be ready
    is_ready, error_output = _wait_for_mcp_server(process, port, timeout=30)
    if not is_ready:
        print("  ❌ MCP server failed to start within 30 seconds")
        if error_output:
            print("  MCP server output:")
            for line in error_output.split("\n")[:20]:  # Show first 20 lines
                if line.strip():
                    print(f"    {line}")
        _stop_mcp_server(process)
        sys.exit(1)
    
    print("  ✓ MCP server started")
    return process


async def perform_interactions(session_id: str, client: AsyncClient) -> None:
    """Perform multi-turn interactions via the chat endpoint.
    
    Reuses the server's chat_endpoint function directly instead of making HTTP requests.
    
    Args:
        session_id: Session ID for the conversation
        client: AsyncClient for making requests (for compatibility, but we call the function directly)
    """
    # Define conversation turns
    turns = [
        "I want to cancel my order for wireless headphones",
        "What was the order ID for that?",
        "Alright, cancel that order please",
    ]
    
    print("=" * 80)
    print("PERFORMING MULTI-TURN INTERACTIONS")
    print("=" * 80)
    print()
    
    # Create a mock request object for the chat_endpoint function
    # The chat_endpoint only needs app.state, so we create a minimal mock
    from types import SimpleNamespace
    
    mock_request = SimpleNamespace()
    mock_request.app = app
    
    for i, user_message in enumerate(turns, 1):
        print(f"Turn {i}: {user_message}")
        print("-" * 80)
        
        try:
            # Call the chat endpoint function directly (reusing server logic)
            chat_request = ChatRequest(session_id=session_id, message=user_message)
            response = await chat_endpoint(chat_request, mock_request)
            
            print(f"Agent: {response.agent}")
            print(f"Response: {response.response}")
            if response.tool_calls:
                print(f"Tool calls: {len(response.tool_calls)}")
            print()
        except Exception as e:
            print(f"❌ Error in turn {i}: {e}")
            import traceback
            traceback.print_exc()
            print()
    
    print("=" * 80)
    print("INTERACTIONS COMPLETE")
    print("=" * 80)
    print()


async def run_interactions(session_id: str | None = None) -> None:
    """Run multi-turn interactions and trace the conversation.
    
    Reuses the server's lifespan and chat_endpoint function directly.
    
    Args:
        session_id: Optional session ID (generates one if not provided)
    """
    if session_id is None:
        session_id = f"trace_demo_{uuid.uuid4().hex[:8]}"
    
    print(f"Starting new session: {session_id}")
    print()
    
    # Check API key
    _check_api_key()
    
    # Ensure MCP server is running (start it if needed)
    mcp_port = int(os.getenv("MCP_PORT", "3000"))
    print("Checking MCP server...")
    mcp_process = _ensure_mcp_server_running(mcp_port)
    if mcp_process is None:
        print("  ✓ MCP server is already running")
    print()
    
    # Set MCP_SERVER_URL if not already set (reuse server's logic)
    if not os.getenv("MCP_SERVER_URL"):
        mcp_service_name = os.getenv("MCP_SERVICE_NAME", "ecommerce-business-mcp")
        mcp_path = os.getenv("MCP_PATH", "/mcp")
        os.environ["MCP_SERVER_URL"] = f"http://localhost:{mcp_port}{mcp_path}"
    
    # Set up server using the same lifespan as the server
    print("Initializing FastAPI server and agents...")
    lifespan_context = None
    client = None
    try:
        # Enter the lifespan context (reuses server's initialization logic)
        lifespan_context = lifespan(app)
        await lifespan_context.__aenter__()
        print("  ✓ Server is ready")
        print()
        
        # Create async client (for compatibility, though we call functions directly)
        client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test"
        )
        
        # Perform interactions (reuses server's chat_endpoint function)
        await perform_interactions(session_id, client)
        
        # Trace the conversation
        print()
        print("=" * 80)
        print("TRACING CONVERSATION")
        print("=" * 80)
        print()
        print_conversation_trace(session_id)
        
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(130)
    except Exception as e:
        print(f"\n❌ Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        if client:
            await client.aclose()
        if lifespan_context:
            try:
                await lifespan_context.__aexit__(None, None, None)
            except Exception as e:
                print(f"  ⚠️  Warning during cleanup: {e}")
        # Always stop MCP server (we always start our own instance)
        if mcp_process:
            print()
            print("Stopping MCP server...")
            _stop_mcp_server(mcp_process)
            print("  ✓ MCP server stopped")


def main() -> None:
    """Main entry point for the script."""
    parser = argparse.ArgumentParser(
        description="Trace multi-turn conversations from the in-memory state store",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  trace_conversation.py e2e_multi_turn_workflow
  trace_conversation.py --list
  trace_conversation.py --interact
  trace_conversation.py --interact --session-id my_session

Note: The state store is in-memory and process-specific. This script can only
access state from the same Python process.
        """
    )
    
    parser.add_argument(
        "session_id",
        nargs="?",
        help="Session ID to trace (use --list to see available sessions)"
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all available sessions"
    )
    parser.add_argument(
        "--interact",
        action="store_true",
        help="Create a new session, perform multi-turn interactions, then trace"
    )
    parser.add_argument(
        "--session-id",
        dest="interact_session_id",
        help="Session ID to use for --interact mode (generates one if not provided)"
    )
    
    args = parser.parse_args()
    
    try:
        if args.interact:
            asyncio.run(run_interactions(args.interact_session_id))
        elif args.list:
            list_all_sessions()
        elif args.session_id:
            print_conversation_trace(args.session_id)
        else:
            parser.print_help()
            sys.exit(1)
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(130)
    except SystemExit:
        raise
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
