"""Comprehensive tests for session history storage.

This module tests the InMemoryStateStore singleton and Message dataclass,
covering all functionality including:
- Singleton behavior
- Session history management (get, append, clear)
- Message storage and retrieval
- Multiple session isolation
- OpenAI format conversion
- Edge cases and error conditions
"""

import pytest
from datetime import datetime
from typing import Dict, Any

from assistant_api.state.memory import InMemoryStateStore, Message


@pytest.fixture
def store():
    """Create a fresh InMemoryStateStore instance for each test.
    
    Note: Since InMemoryStateStore is a singleton, we need to reset
    its internal state between tests to ensure isolation.
    """
    # Get the singleton instance
    store_instance = InMemoryStateStore()
    
    # Clear all sessions to ensure clean state
    # We need to access the private _store to clear it
    store_instance._store.clear()
    
    yield store_instance
    
    # Cleanup: clear all sessions after test
    store_instance._store.clear()


@pytest.fixture
def sample_message():
    """Create a sample message for testing."""
    return Message(
        role="user",
        content="Hello, I want to cancel my order",
        tool_calls=[],
        tool_call_id=None,
    )


@pytest.fixture
def sample_message_with_tools():
    """Create a sample message with tool calls for testing."""
    return Message(
        role="assistant",
        content="",
        tool_calls=[
            {
                "id": "call_123",
                "type": "function",
                "function": {
                    "name": "cancel_order",
                    "arguments": '{"order_id": "ORD-0001"}'
                }
            }
        ],
        tool_call_id=None,
    )


@pytest.fixture
def sample_message_with_tool_call_id():
    """Create a sample message with tool_call_id for testing."""
    return Message(
        role="tool",
        content='{"status": "success"}',
        tool_calls=[],
        tool_call_id="call_123",
    )


class TestSingletonBehavior:
    """Test that InMemoryStateStore behaves as a singleton."""
    
    def test_singleton_returns_same_instance(self):
        """Test that multiple calls return the same instance."""
        store1 = InMemoryStateStore()
        store2 = InMemoryStateStore()
        
        assert store1 is store2
        assert id(store1) == id(store2)
    
    def test_singleton_shares_state(self, store):
        """Test that singleton shares state across instances."""
        session_id = "test_singleton"
        message = Message(role="user", content="Test message")
        
        store.append_message(session_id, message)
        
        # Get a new reference to the singleton
        store2 = InMemoryStateStore()
        history = store2.get_session_history(session_id)
        
        assert len(history) == 1
        assert history[0].content == "Test message"


class TestMessageDataclass:
    """Test the Message dataclass structure and defaults."""
    
    def test_message_creation_with_required_fields(self):
        """Test creating a message with only required fields."""
        message = Message(role="user", content="Hello")
        
        assert message.role == "user"
        assert message.content == "Hello"
        assert message.tool_calls == []
        assert message.tool_call_id is None
        assert isinstance(message.timestamp, datetime)
    
    def test_message_creation_with_all_fields(self):
        """Test creating a message with all fields specified."""
        timestamp = datetime(2024, 1, 1, 12, 0, 0)
        tool_calls = [{"id": "call_1", "type": "function"}]
        
        message = Message(
            role="assistant",
            content="Response",
            tool_calls=tool_calls,
            tool_call_id="call_1",
            timestamp=timestamp,
        )
        
        assert message.role == "assistant"
        assert message.content == "Response"
        assert message.tool_calls == tool_calls
        assert message.tool_call_id == "call_1"
        assert message.timestamp == timestamp
    
    def test_message_default_tool_calls_is_empty_list(self):
        """Test that tool_calls defaults to empty list."""
        message = Message(role="user", content="Test")
        
        assert message.tool_calls == []
        assert isinstance(message.tool_calls, list)
    
    def test_message_timestamp_auto_generated(self):
        """Test that timestamp is automatically generated if not provided."""
        before = datetime.now()
        message = Message(role="user", content="Test")
        after = datetime.now()
        
        assert before <= message.timestamp <= after


class TestGetSessionHistory:
    """Test getting session history."""
    
    def test_get_empty_session_returns_empty_list(self, store):
        """Test that getting history for non-existent session returns empty list."""
        history = store.get_session_history("non_existent_session")
        
        assert history == []
        assert isinstance(history, list)
    
    def test_get_session_after_append(self, store, sample_message):
        """Test getting history after appending a message."""
        session_id = "test_session"
        
        store.append_message(session_id, sample_message)
        history = store.get_session_history(session_id)
        
        assert len(history) == 1
        assert history[0] == sample_message
    
    def test_get_session_returns_reference(self, store, sample_message):
        """Test that get_session_history returns a reference to the actual list in the store.
        
        Note: This means modifications to the returned list will affect the store.
        This is the current implementation behavior.
        """
        session_id = "test_session"
        
        store.append_message(session_id, sample_message)
        history = store.get_session_history(session_id)
        
        # Modify the returned list
        extra_message = Message(role="user", content="Extra")
        history.append(extra_message)
        
        # Store should be affected (returns reference, not copy)
        stored_history = store.get_session_history(session_id)
        assert len(stored_history) == 2
        assert stored_history[0] == sample_message
        assert stored_history[1] == extra_message


class TestAppendMessage:
    """Test appending messages to session history."""
    
    def test_append_to_new_session_creates_session(self, store, sample_message):
        """Test that appending to a new session creates the session."""
        session_id = "new_session"
        
        store.append_message(session_id, sample_message)
        history = store.get_session_history(session_id)
        
        assert len(history) == 1
        assert history[0] == sample_message
    
    def test_append_multiple_messages_preserves_order(self, store):
        """Test that multiple messages are stored in order."""
        session_id = "test_session"
        
        message1 = Message(role="user", content="First")
        message2 = Message(role="assistant", content="Second")
        message3 = Message(role="user", content="Third")
        
        store.append_message(session_id, message1)
        store.append_message(session_id, message2)
        store.append_message(session_id, message3)
        
        history = store.get_session_history(session_id)
        
        assert len(history) == 3
        assert history[0].content == "First"
        assert history[1].content == "Second"
        assert history[2].content == "Third"
    
    def test_append_message_with_empty_content(self, store):
        """Test appending a message with empty content."""
        session_id = "test_session"
        message = Message(role="assistant", content="")
        
        store.append_message(session_id, message)
        history = store.get_session_history(session_id)
        
        assert len(history) == 1
        assert history[0].content == ""
    
    def test_append_message_with_tool_calls(self, store, sample_message_with_tools):
        """Test appending a message with tool calls."""
        session_id = "test_session"
        
        store.append_message(session_id, sample_message_with_tools)
        history = store.get_session_history(session_id)
        
        assert len(history) == 1
        assert len(history[0].tool_calls) == 1
        assert history[0].tool_calls[0]["function"]["name"] == "cancel_order"
    
    def test_append_message_with_tool_call_id(self, store, sample_message_with_tool_call_id):
        """Test appending a message with tool_call_id."""
        session_id = "test_session"
        
        store.append_message(session_id, sample_message_with_tool_call_id)
        history = store.get_session_history(session_id)
        
        assert len(history) == 1
        assert history[0].tool_call_id == "call_123"
    
    @pytest.mark.parametrize("role", ["user", "assistant", "system", "tool"])
    def test_append_message_with_different_roles(self, store, role):
        """Test appending messages with different roles."""
        session_id = "test_session"
        message = Message(role=role, content=f"Message from {role}")
        
        store.append_message(session_id, message)
        history = store.get_session_history(session_id)
        
        assert len(history) == 1
        assert history[0].role == role


class TestClearSession:
    """Test clearing session history."""
    
    def test_clear_existing_session_removes_history(self, store, sample_message):
        """Test that clearing an existing session removes all history."""
        session_id = "test_session"
        
        store.append_message(session_id, sample_message)
        assert len(store.get_session_history(session_id)) == 1
        
        store.clear_session(session_id)
        history = store.get_session_history(session_id)
        
        assert history == []
        assert len(history) == 0
    
    def test_clear_non_existent_session_no_error(self, store):
        """Test that clearing a non-existent session doesn't raise an error."""
        session_id = "non_existent"
        
        # Should not raise an exception
        store.clear_session(session_id)
        
        # Verify it's still empty
        history = store.get_session_history(session_id)
        assert history == []
    
    def test_clear_session_does_not_affect_other_sessions(self, store):
        """Test that clearing one session doesn't affect others."""
        session1 = "session_1"
        session2 = "session_2"
        
        message1 = Message(role="user", content="Session 1 message")
        message2 = Message(role="user", content="Session 2 message")
        
        store.append_message(session1, message1)
        store.append_message(session2, message2)
        
        store.clear_session(session1)
        
        # Session 1 should be empty
        assert len(store.get_session_history(session1)) == 0
        
        # Session 2 should still have its message
        history2 = store.get_session_history(session2)
        assert len(history2) == 1
        assert history2[0].content == "Session 2 message"
    
    def test_clear_and_reuse_session(self, store):
        """Test that a cleared session can be reused."""
        session_id = "test_session"
        
        message1 = Message(role="user", content="First")
        message2 = Message(role="user", content="Second")
        
        store.append_message(session_id, message1)
        store.clear_session(session_id)
        store.append_message(session_id, message2)
        
        history = store.get_session_history(session_id)
        
        assert len(history) == 1
        assert history[0].content == "Second"


class TestMultipleSessions:
    """Test isolation between multiple sessions."""
    
    def test_sessions_are_isolated(self, store):
        """Test that different sessions maintain separate histories."""
        session1 = "session_1"
        session2 = "session_2"
        
        message1 = Message(role="user", content="Message 1")
        message2 = Message(role="user", content="Message 2")
        
        store.append_message(session1, message1)
        store.append_message(session2, message2)
        
        history1 = store.get_session_history(session1)
        history2 = store.get_session_history(session2)
        
        assert len(history1) == 1
        assert len(history2) == 1
        assert history1[0].content == "Message 1"
        assert history2[0].content == "Message 2"
    
    def test_multiple_sessions_can_have_same_message_content(self, store):
        """Test that different sessions can have messages with same content."""
        session1 = "session_1"
        session2 = "session_2"
        
        message = Message(role="user", content="Same content")
        
        store.append_message(session1, message)
        store.append_message(session2, message)
        
        history1 = store.get_session_history(session1)
        history2 = store.get_session_history(session2)
        
        assert len(history1) == 1
        assert len(history2) == 1
        # Messages should be equal but may be different objects
        assert history1[0].content == history2[0].content


class TestOpenAIFormat:
    """Test conversion to OpenAI message format."""
    
    def test_to_openai_format_empty_session(self, store):
        """Test converting empty session to OpenAI format."""
        session_id = "empty_session"
        
        formatted = store.to_openai_format(session_id)
        
        assert formatted == []
        assert isinstance(formatted, list)
    
    def test_to_openai_format_basic_message(self, store, sample_message):
        """Test converting basic message to OpenAI format."""
        session_id = "test_session"
        
        store.append_message(session_id, sample_message)
        formatted = store.to_openai_format(session_id)
        
        assert len(formatted) == 1
        assert formatted[0]["role"] == "user"
        assert formatted[0]["content"] == "Hello, I want to cancel my order"
        assert "tool_calls" not in formatted[0]
        assert "tool_call_id" not in formatted[0]
    
    def test_to_openai_format_with_tool_calls(self, store, sample_message_with_tools):
        """Test converting message with tool calls to OpenAI format."""
        session_id = "test_session"
        
        store.append_message(session_id, sample_message_with_tools)
        formatted = store.to_openai_format(session_id)
        
        assert len(formatted) == 1
        assert formatted[0]["role"] == "assistant"
        assert "tool_calls" in formatted[0]
        assert len(formatted[0]["tool_calls"]) == 1
        assert formatted[0]["tool_calls"][0]["function"]["name"] == "cancel_order"
    
    def test_to_openai_format_with_tool_call_id(self, store, sample_message_with_tool_call_id):
        """Test converting message with tool_call_id to OpenAI format."""
        session_id = "test_session"
        
        store.append_message(session_id, sample_message_with_tool_call_id)
        formatted = store.to_openai_format(session_id)
        
        assert len(formatted) == 1
        assert formatted[0]["role"] == "tool"
        assert "tool_call_id" in formatted[0]
        assert formatted[0]["tool_call_id"] == "call_123"
    
    def test_to_openai_format_multiple_messages(self, store):
        """Test converting multiple messages to OpenAI format."""
        session_id = "test_session"
        
        message1 = Message(role="user", content="Hello")
        message2 = Message(role="assistant", content="Hi there")
        message3 = Message(role="user", content="Cancel my order")
        
        store.append_message(session_id, message1)
        store.append_message(session_id, message2)
        store.append_message(session_id, message3)
        
        formatted = store.to_openai_format(session_id)
        
        assert len(formatted) == 3
        assert formatted[0]["role"] == "user"
        assert formatted[0]["content"] == "Hello"
        assert formatted[1]["role"] == "assistant"
        assert formatted[1]["content"] == "Hi there"
        assert formatted[2]["role"] == "user"
        assert formatted[2]["content"] == "Cancel my order"
    
    def test_to_openai_format_preserves_order(self, store):
        """Test that OpenAI format conversion preserves message order."""
        session_id = "test_session"
        
        messages = [
            Message(role="user", content=f"Message {i}")
            for i in range(5)
        ]
        
        for msg in messages:
            store.append_message(session_id, msg)
        
        formatted = store.to_openai_format(session_id)
        
        assert len(formatted) == 5
        for i, msg_dict in enumerate(formatted):
            assert msg_dict["content"] == f"Message {i}"
    
    def test_to_openai_format_omits_empty_tool_calls(self, store):
        """Test that empty tool_calls list is not included in OpenAI format."""
        session_id = "test_session"
        message = Message(role="assistant", content="Response", tool_calls=[])
        
        store.append_message(session_id, message)
        formatted = store.to_openai_format(session_id)
        
        assert len(formatted) == 1
        assert "tool_calls" not in formatted[0]
    
    def test_to_openai_format_omits_none_tool_call_id(self, store):
        """Test that None tool_call_id is not included in OpenAI format."""
        session_id = "test_session"
        message = Message(role="tool", content="Result", tool_call_id=None)
        
        store.append_message(session_id, message)
        formatted = store.to_openai_format(session_id)
        
        assert len(formatted) == 1
        assert "tool_call_id" not in formatted[0]
    
    def test_to_openai_format_complex_message(self, store):
        """Test converting a complex message with all optional fields."""
        session_id = "test_session"
        message = Message(
            role="assistant",
            content="I'll help you cancel that order",
            tool_calls=[
                {
                    "id": "call_abc",
                    "type": "function",
                    "function": {
                        "name": "cancel_order",
                        "arguments": '{"order_id": "ORD-0001"}'
                    }
                }
            ],
            tool_call_id=None,
        )
        
        store.append_message(session_id, message)
        formatted = store.to_openai_format(session_id)
        
        assert len(formatted) == 1
        msg = formatted[0]
        assert msg["role"] == "assistant"
        assert msg["content"] == "I'll help you cancel that order"
        assert "tool_calls" in msg
        assert len(msg["tool_calls"]) == 1
        assert "tool_call_id" not in msg  # None values are omitted


class TestEdgeCases:
    """Test edge cases and error conditions."""
    
    def test_empty_session_id(self, store, sample_message):
        """Test handling of empty session ID."""
        session_id = ""
        
        store.append_message(session_id, sample_message)
        history = store.get_session_history(session_id)
        
        assert len(history) == 1
        assert history[0] == sample_message
    
    def test_very_long_session_id(self, store, sample_message):
        """Test handling of very long session ID."""
        session_id = "a" * 1000
        
        store.append_message(session_id, sample_message)
        history = store.get_session_history(session_id)
        
        assert len(history) == 1
    
    def test_very_long_message_content(self, store):
        """Test handling of very long message content."""
        session_id = "test_session"
        long_content = "x" * 10000
        message = Message(role="user", content=long_content)
        
        store.append_message(session_id, message)
        history = store.get_session_history(session_id)
        
        assert len(history) == 1
        assert len(history[0].content) == 10000
    
    def test_message_with_special_characters(self, store):
        """Test handling of messages with special characters."""
        session_id = "test_session"
        special_content = "Hello! @#$%^&*() \n\t\r Unicode: 你好 🎉"
        message = Message(role="user", content=special_content)
        
        store.append_message(session_id, message)
        history = store.get_session_history(session_id)
        
        assert len(history) == 1
        assert history[0].content == special_content
    
    def test_multiple_tool_calls_in_message(self, store):
        """Test message with multiple tool calls."""
        session_id = "test_session"
        message = Message(
            role="assistant",
            content="",
            tool_calls=[
                {"id": "call_1", "type": "function", "function": {"name": "tool1", "arguments": "{}"}},
                {"id": "call_2", "type": "function", "function": {"name": "tool2", "arguments": "{}"}},
                {"id": "call_3", "type": "function", "function": {"name": "tool3", "arguments": "{}"}},
            ],
        )
        
        store.append_message(session_id, message)
        formatted = store.to_openai_format(session_id)
        
        assert len(formatted) == 1
        assert len(formatted[0]["tool_calls"]) == 3
    
    def test_message_timestamp_preservation(self, store):
        """Test that message timestamps are preserved in storage."""
        session_id = "test_session"
        specific_time = datetime(2024, 1, 15, 10, 30, 45)
        message = Message(role="user", content="Test", timestamp=specific_time)
        
        store.append_message(session_id, message)
        history = store.get_session_history(session_id)
        
        assert len(history) == 1
        assert history[0].timestamp == specific_time

