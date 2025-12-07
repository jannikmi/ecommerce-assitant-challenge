#!/usr/bin/env python3
"""Demo script to start the system and run a multi-turn conversation.

This script:
1. Starts the system using docker-compose via `make docker-up`
2. Waits for the API to be ready
3. Sends multiple user messages to the chat endpoint
4. Prints the full conversation including user messages and API responses

Usage:
    uv run python scripts/demo_conversation.py
"""

import subprocess
import sys
import time
import json
from pathlib import Path
from typing import Any

import httpx


API_URL = "http://localhost:8000"
HEALTH_ENDPOINT = f"{API_URL}/health"
CHAT_ENDPOINT = f"{API_URL}/chat"
MAX_WAIT_TIME = 120  # Maximum seconds to wait for API to be ready
HEALTH_CHECK_INTERVAL = 2  # Seconds between health check attempts


def print_section(title: str) -> None:
    """Print a formatted section header.
    
    Args:
        title: Section title to display
    """
    print("\n" + "=" * 80)
    print(f"  {title}")
    print("=" * 80 + "\n")


def print_message(role: str, content: str, metadata: dict[str, Any] | None = None) -> None:
    """Print a formatted message in the conversation.
    
    Args:
        role: Message role (e.g., "User", "Assistant")
        content: Message content
        metadata: Optional metadata to display (e.g., agent, tool_calls)
    """
    print(f"\n[{role}]")
    print("-" * 80)
    print(content)
    
    if metadata:
        if "agent" in metadata:
            print(f"\nAgent: {metadata['agent']}")
        if "tool_calls" in metadata and metadata["tool_calls"]:
            print("\nTool Calls:")
            for i, tc in enumerate(metadata["tool_calls"], 1):
                print(f"  {i}. {tc.get('tool', 'unknown')}")
                if "input" in tc:
                    input_str = json.dumps(tc["input"], indent=4)
                    print(f"     Input: {input_str}")
                if "result" in tc:
                    result_str = json.dumps(tc["result"], indent=4, default=str)
                    # Truncate very long results
                    if len(result_str) > 500:
                        result_str = result_str[:500] + "\n     ... (truncated)"
                    print(f"     Result: {result_str}")
        if "handover" in metadata and metadata["handover"]:
            print(f"\nHandover: {metadata['handover']}")
    
    print()


class DockerComposeManager:
    """Context manager for managing Docker Compose lifecycle.
    
    Ensures proper initialization and cleanup of Docker resources.
    Starts docker-compose on entry and stops it on exit (even if errors occur).
    
    Example:
        with DockerComposeManager() as manager:
            # API is ready here
            run_conversation(messages)
        # Docker resources are cleaned up here
    """
    
    def __init__(self, project_root: Path | None = None) -> None:
        """Initialize the Docker Compose manager.
        
        Args:
            project_root: Root directory of the project. If None, auto-detects from script location.
        """
        if project_root is None:
            project_root = Path(__file__).parent.parent
        self.project_root = project_root
        self._started = False
    
    def _start_docker_compose(self) -> None:
        """Start the system using docker-compose via make command.
        
        Raises:
            RuntimeError: If the make command fails
        """
        print_section("Starting System with Docker Compose")
        
        makefile_path = self.project_root / "Makefile"
        
        if not makefile_path.exists():
            raise RuntimeError(f"Makefile not found at {makefile_path}")
        
        print("Running: make docker-up")
        result = subprocess.run(
            ["make", "docker-up"],
            cwd=self.project_root,
            capture_output=True,
            text=True
        )
        
        if result.returncode != 0:
            print(f"Error output: {result.stderr}")
            raise RuntimeError(f"Failed to start docker-compose: {result.stderr}")
        
        print("✓ Docker compose started successfully")
        self._started = True
    
    def _stop_docker_compose(self) -> None:
        """Stop the system using docker-compose via make command.
        
        Silently handles errors to ensure cleanup always attempts to run.
        """
        if not self._started:
            return
        
        print_section("Stopping Docker Compose")
        print("Running: make docker-down")
        
        try:
            result = subprocess.run(
                ["make", "docker-down"],
                cwd=self.project_root,
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode == 0:
                print("✓ Docker compose stopped successfully")
            else:
                print(f"⚠️  Warning: docker-down returned non-zero exit code: {result.stderr}")
        except subprocess.TimeoutExpired:
            print("⚠️  Warning: docker-down timed out")
        except Exception as e:
            print(f"⚠️  Warning: Error stopping docker-compose: {e}")
    
    def _wait_for_api_ready(self) -> None:
        """Wait for the API to be ready by checking both health and chat endpoints.
        
        First checks the health endpoint, then verifies the chat endpoint is ready
        by making a test request. This ensures agents are fully initialized.
        
        Raises:
            RuntimeError: If the API doesn't become ready within MAX_WAIT_TIME seconds
        """
        print_section("Waiting for API to be Ready")
        
        start_time = time.time()
        attempts = 0
        health_ready = False
        
        # Step 1: Wait for health endpoint
        while time.time() - start_time < MAX_WAIT_TIME:
            attempts += 1
            try:
                response = httpx.get(HEALTH_ENDPOINT, timeout=5)
                if response.status_code == 200:
                    health_ready = True
                    elapsed = time.time() - start_time
                    print(f"✓ Health endpoint ready (took {elapsed:.1f} seconds, {attempts} attempts)")
                    break
            except (httpx.RequestError, httpx.TimeoutException):
                if attempts % 5 == 0:  # Print status every 5 attempts
                    elapsed = time.time() - start_time
                    print(f"  Waiting for health endpoint... ({elapsed:.1f}s elapsed, attempt {attempts})")
            
            time.sleep(HEALTH_CHECK_INTERVAL)
        
        if not health_ready:
            raise RuntimeError(
                f"Health endpoint did not become ready within {MAX_WAIT_TIME} seconds. "
                "Please check docker-compose logs with 'make docker-logs'"
            )
        
        # Step 2: Wait for chat endpoint to be ready (agents initialized)
        # Add a small delay to allow agents to finish initializing
        print("  Waiting for agents to initialize...")
        time.sleep(2)
        
        # Verify chat endpoint is ready with a test request
        chat_ready = False
        chat_attempts = 0
        max_chat_attempts = 10
        
        while chat_attempts < max_chat_attempts:
            chat_attempts += 1
            try:
                # Make a simple test request to verify chat endpoint is ready
                response = httpx.post(
                    CHAT_ENDPOINT,
                    json={"session_id": "__test__", "message": "test"},
                    timeout=10
                )
                # Accept both 200 (success) and 500 (agent error) as "ready"
                # 500 means the endpoint is up but might have agent issues, which is fine for readiness
                if response.status_code in (200, 500):
                    chat_ready = True
                    print(f"✓ Chat endpoint ready (test attempt {chat_attempts})")
                    break
            except (httpx.RequestError, httpx.TimeoutException) as e:
                if chat_attempts % 2 == 0:
                    print(f"  Waiting for chat endpoint... (attempt {chat_attempts}/{max_chat_attempts})")
                time.sleep(1)
        
        if not chat_ready:
            print("⚠️  Warning: Chat endpoint readiness check failed, but continuing anyway...")
            print("  The first request may fail - retries will be attempted.")
        
        total_elapsed = time.time() - start_time
        print(f"✓ API is fully ready! (total time: {total_elapsed:.1f} seconds)")
    
    def __enter__(self) -> "DockerComposeManager":
        """Enter the context manager - start docker-compose and wait for API.
        
        Returns:
            Self for use in 'with' statement
            
        Raises:
            RuntimeError: If docker-compose fails to start or API doesn't become ready
        """
        self._start_docker_compose()
        self._wait_for_api_ready()
        return self
    
    def __exit__(self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: Any) -> None:
        """Exit the context manager - stop docker-compose.
        
        Always attempts cleanup, even if an exception occurred.
        
        Args:
            exc_type: Exception type if an exception occurred, None otherwise
            exc_val: Exception value if an exception occurred, None otherwise
            exc_tb: Exception traceback if an exception occurred, None otherwise
        """
        self._stop_docker_compose()


def send_chat_message(client: httpx.Client, session_id: str, message: str, max_retries: int = 3) -> dict[str, Any]:
    """Send a chat message to the API and return the response.
    
    Includes retry logic for transient connection errors, which can occur
    immediately after the API becomes ready.
    
    Args:
        client: HTTP client for making requests
        session_id: Session ID for the conversation
        message: User message to send
        max_retries: Maximum number of retry attempts for connection errors
        
    Returns:
        Parsed JSON response from the API
        
    Raises:
        RuntimeError: If the API request fails after all retries
    """
    last_error = None
    
    for attempt in range(1, max_retries + 1):
        try:
            response = client.post(
                CHAT_ENDPOINT,
                json={"session_id": session_id, "message": message},
                timeout=60.0  # LLM calls can take time
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            # Don't retry on HTTP status errors (4xx, 5xx) - these are not transient
            error_detail = "Unknown error"
            try:
                error_detail = e.response.json().get("detail", str(e))
            except Exception:
                error_detail = str(e)
            raise RuntimeError(f"API request failed: {error_detail}")
        except (httpx.RequestError, httpx.TimeoutException) as e:
            last_error = e
            if attempt < max_retries:
                # Wait before retrying, with exponential backoff
                wait_time = min(2 ** attempt, 5)  # Max 5 seconds
                time.sleep(wait_time)
                continue
            # If this was the last attempt, raise the error
    
    # All retries exhausted
    raise RuntimeError(f"Failed to connect to API after {max_retries} attempts: {last_error}")


def run_conversation(messages: list[str], session_id: str = "demo_session") -> None:
    """Run a multi-turn conversation with the API.
    
    Args:
        messages: List of user messages to send
        session_id: Session ID for the conversation
    """
    print_section("Running Conversation")
    
    with httpx.Client() as client:
        for i, user_message in enumerate(messages, 1):
            print(f"\n{'=' * 80}")
            print(f"Turn {i}/{len(messages)}")
            print(f"{'=' * 80}\n")
            
            # Print user message
            print_message("User", user_message)
            
            # Send message and get response
            try:
                response = send_chat_message(client, session_id, user_message)
                
                # Extract response components
                assistant_message = response.get("response", "")
                agent = response.get("agent", "unknown")
                tool_calls = response.get("tool_calls", [])
                handover = response.get("handover")
                
                # Print assistant response
                metadata = {
                    "agent": agent,
                    "tool_calls": tool_calls,
                    "handover": handover
                }
                print_message("Assistant", assistant_message, metadata)
                
            except RuntimeError as e:
                print(f"❌ Error: {e}")
                print("Continuing with next message...\n")
                continue


def main() -> None:
    """Main entry point for the demo script."""
    try:
        # Example conversation messages
        # You can customize these to test different scenarios
        # Using ORD-0001: valid order for user123, pending status, 12h old (cancellable)
        conversation_messages = [
            "Hello, I'd like to cancel my order",
            "My order ID is ORD-0001",
            "What's the status of my order?",
        ]
        
        # Use context manager to ensure Docker resources are properly initialized and cleaned up
        with DockerComposeManager() as docker_manager:
            # API is ready here - run the conversation
            run_conversation(conversation_messages)
            
            print_section("Conversation Complete")
            print("✓ Demo completed successfully!")
        # Docker resources are automatically cleaned up here
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user")
        # Docker resources will be cleaned up by context manager
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Error: {e}")
        # Docker resources will be cleaned up by context manager
        sys.exit(1)


if __name__ == "__main__":
    main()

