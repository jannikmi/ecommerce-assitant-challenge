#!/usr/bin/env python3
"""Demo script to populate state store and demonstrate trace_conversation.py.

This script creates a sample multi-turn conversation in the state store,
then demonstrates the trace_conversation script.
"""

import sys
import json
from pathlib import Path
from datetime import datetime, timedelta

# Add src to path to import modules
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from assistant_api.state.memory import InMemoryStateStore, Message


def create_demo_conversation():
    """Create a sample multi-turn conversation in the state store."""
    store = InMemoryStateStore()
    session_id = "demo_session_123"
    
    # Clear any existing session
    store.clear_session(session_id)
    
    base_time = datetime.now() - timedelta(minutes=10)
    
    # Turn 1: User asks about cancellation
    store.append_message(session_id, Message(
        role="user",
        content="I want to cancel my order for wireless headphones",
        timestamp=base_time
    ))
    
    # Assistant responds with tool calls
    store.append_message(session_id, Message(
        role="assistant",
        content=None,
        tool_calls=[
            {
                "id": "call_abc123",
                "type": "function",
                "function": {
                    "name": "trigger_order_cancellation",
                    "arguments": json.dumps({"product_name": "wireless headphones"})
                }
            }
        ],
        timestamp=base_time + timedelta(seconds=2)
    ))
    
    # Tool result: Order identification
    store.append_message(session_id, Message(
        role="tool",
        content=json.dumps({
            "order_id": "ORD-1234",
            "status": "active",
            "cancellable": True
        }),
        tool_call_id="call_abc123",
        timestamp=base_time + timedelta(seconds=3)
    ))
    
    # Assistant final response
    store.append_message(session_id, Message(
        role="assistant",
        content="I found your order ORD-1234 for wireless headphones. I can help you cancel it.",
        timestamp=base_time + timedelta(seconds=4)
    ))
    
    # Turn 2: User asks for order ID
    turn2_time = base_time + timedelta(minutes=2)
    store.append_message(session_id, Message(
        role="user",
        content="What was the order ID for that?",
        timestamp=turn2_time
    ))
    
    # Assistant responds
    store.append_message(session_id, Message(
        role="assistant",
        content="The order ID is ORD-1234.",
        timestamp=turn2_time + timedelta(seconds=1)
    ))
    
    # Turn 3: User asks to cancel
    turn3_time = base_time + timedelta(minutes=5)
    store.append_message(session_id, Message(
        role="user",
        content="Alright, cancel that order please",
        timestamp=turn3_time
    ))
    
    # Assistant with tool call
    store.append_message(session_id, Message(
        role="assistant",
        content=None,
        tool_calls=[
            {
                "id": "call_xyz789",
                "type": "function",
                "function": {
                    "name": "trigger_order_cancellation",
                    "arguments": json.dumps({"order_id": "ORD-1234"})
                }
            }
        ],
        timestamp=turn3_time + timedelta(seconds=2)
    ))
    
    # Tool result: Cancellation successful
    store.append_message(session_id, Message(
        role="tool",
        content=json.dumps({
            "status": "cancelled",
            "order_id": "ORD-1234",
            "refunded": True,
            "message": "Order successfully cancelled"
        }),
        tool_call_id="call_xyz789",
        timestamp=turn3_time + timedelta(seconds=3)
    ))
    
    # Assistant final response
    store.append_message(session_id, Message(
        role="assistant",
        content="Your order ORD-1234 has been successfully cancelled. A refund has been processed.",
        timestamp=turn3_time + timedelta(seconds=4)
    ))
    
    print(f"✅ Created demo conversation with session_id: {session_id}")
    print(f"   Total messages: {len(store.get_session_history(session_id))}")
    print()
    return session_id


if __name__ == "__main__":
    print("Creating demo conversation...")
    print()
    session_id = create_demo_conversation()
    
    print("Now running trace_conversation.py...")
    print("=" * 80)
    print()
    
    # Import and run the trace script
    from trace_conversation import print_conversation_trace
    print_conversation_trace(session_id)


