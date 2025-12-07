from typing import Dict, List, Any
from dataclasses import dataclass, field
from datetime import datetime

@dataclass
class Message:
    role: str
    content: str
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    tool_call_id: str | None = None
    timestamp: datetime = field(default_factory=datetime.now)

class InMemoryStateStore:
    """
    Singleton in-memory store for conversational state.
    """
    _instance = None
    _store: Dict[str, List[Message]] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(InMemoryStateStore, cls).__new__(cls)
            cls._store = {}
        return cls._instance

    def get_session_history(self, session_id: str) -> List[Message]:
        """Returns the message history for a session."""
        return self._store.get(session_id, [])

    def append_message(self, session_id: str, message: Message):
        """Appends a message to the session history."""
        if session_id not in self._store:
            self._store[session_id] = []
        self._store[session_id].append(message)

    def clear_session(self, session_id: str):
        """Clears the history for a session."""
        if session_id in self._store:
            del self._store[session_id]

    def to_openai_format(self, session_id: str) -> List[Dict[str, Any]]:
        """Converts session history to OpenAI message format."""
        history = self.get_session_history(session_id)
        formatted = []
        for msg in history:
            m = {"role": msg.role, "content": msg.content}
            if msg.tool_calls:
                m["tool_calls"] = msg.tool_calls
            if msg.tool_call_id:
                m["tool_call_id"] = msg.tool_call_id
            formatted.append(m)
        return formatted

