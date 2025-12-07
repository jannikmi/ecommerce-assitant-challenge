from pathlib import Path
import re
from typing import Dict, Any
from assistant_api.agent_base.exceptions import AgentBaseError

class PromptTemplate:
    """Handles loading and rendering of prompt templates from files.
    
    Supports {{variable}} syntax for template substitution, which is more
    intuitive than Python's default $variable syntax for prompts.
    """

    def __init__(self, template_path: Path):
        """
        Initialize the PromptTemplate.

        Args:
            template_path: Path to the template file.
        """
        self.template_path = template_path
        self._template_content: str | None = None

    def _load(self) -> None:
        """Load the template from the file if not already loaded."""
        if self._template_content is None:
            if not self.template_path.exists():
                raise AgentBaseError(f"Prompt template file not found: {self.template_path}")
            
            try:
                self._template_content = self.template_path.read_text(encoding="utf-8")
            except Exception as e:
                raise AgentBaseError(f"Failed to load prompt template from {self.template_path}: {e}")

    def render(self, variables: Dict[str, Any]) -> str:
        """
        Render the template with the provided variables.
        
        Supports:
        - {{variable}} syntax for variable substitution
        - {% if variable %} ... {% endif %} for conditional blocks

        Args:
            variables: A dictionary of variables to substitute into the template.

        Returns:
            The rendered prompt string.
        
        Raises:
            AgentBaseError: If there are missing variables or rendering fails.
        """
        self._load()
        if self._template_content is None:
            raise AgentBaseError("Template failed to load unexpectedly.")
        
        try:
            result = self._template_content
            
            # First, handle {% if variable %} ... {% endif %} conditional blocks
            # Pattern matches {% if var_name %} ... {% endif %}
            if_pattern = r'\{%\s*if\s+(\w+)\s*%\}(.*?)\{%\s*endif\s*%\}'
            
            def process_if_block(match):
                var_name = match.group(1)
                block_content = match.group(2)
                
                # Check if variable exists and is truthy
                var_value = variables.get(var_name)
                if var_value and var_value is not None:
                    # Variable is truthy, include the block content
                    return block_content
                else:
                    # Variable is falsy or missing, exclude the block
                    return ""
            
            result = re.sub(if_pattern, process_if_block, result, flags=re.DOTALL)
            
            # Then, replace {{variable}} with values from variables dict
            # Pattern matches {{variable_name}} where variable_name is alphanumeric or underscore
            pattern = r'\{\{(\w+)\}\}'
            
            def replacer(match):
                var_name = match.group(1)
                if var_name not in variables:
                    # Raise error for missing required variables
                    raise KeyError(var_name)
                value = variables[var_name]
                # Convert to string and handle None
                return str(value) if value is not None else ""
            
            result = re.sub(pattern, replacer, result)
            
            # Check if any placeholders remain (shouldn't happen after substitution)
            remaining_placeholders = re.findall(pattern, result)
            if remaining_placeholders:
                raise AgentBaseError(f"Missing variables in prompt template: {remaining_placeholders}")
            
            return result
        except KeyError as e:
            raise AgentBaseError(f"Missing variable in prompt template: {e}")
        except Exception as e:
            raise AgentBaseError(f"Error rendering prompt template: {e}")

