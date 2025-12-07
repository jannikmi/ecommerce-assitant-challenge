from pathlib import Path
from string import Template
from typing import Dict, Any
from assistant_api.agent_base.exceptions import AgentBaseError

class PromptTemplate:
    """Handles loading and rendering of prompt templates from files."""

    def __init__(self, template_path: Path):
        """
        Initialize the PromptTemplate.

        Args:
            template_path: Path to the template file.
        """
        self.template_path = template_path
        self._template_content: str | None = None
        self._template: Template | None = None

    def _load(self) -> None:
        """Load the template from the file if not already loaded."""
        if self._template is None:
            if not self.template_path.exists():
                raise AgentBaseError(f"Prompt template file not found: {self.template_path}")
            
            try:
                self._template_content = self.template_path.read_text(encoding="utf-8")
                self._template = Template(self._template_content)
            except Exception as e:
                raise AgentBaseError(f"Failed to load prompt template from {self.template_path}: {e}")

    def render(self, variables: Dict[str, Any]) -> str:
        """
        Render the template with the provided variables.

        Args:
            variables: A dictionary of variables to substitute into the template.

        Returns:
            The rendered prompt string.
        
        Raises:
            AgentBaseError: If there are missing variables or rendering fails.
        """
        self._load()
        if self._template is None: # Should be loaded by _load()
             raise AgentBaseError("Template failed to load unexpectedly.")
            
        try:
            return self._template.substitute(variables)
        except KeyError as e:
            raise AgentBaseError(f"Missing variable in prompt template: {e}")
        except Exception as e:
            raise AgentBaseError(f"Error rendering prompt template: {e}")

