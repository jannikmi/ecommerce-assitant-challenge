"""Tests for LLMInterface abstract base class."""

import pytest
from assistant_api.inference.llm_interface import LLMInterface


def test_llm_interface_cannot_be_instantiated():
    """Test that LLMInterface cannot be instantiated directly."""
    with pytest.raises(TypeError):
        LLMInterface()

