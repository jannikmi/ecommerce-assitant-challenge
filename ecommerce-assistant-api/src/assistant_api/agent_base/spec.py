from pathlib import Path
from typing import Dict, List, Type, Any, Optional
from pydantic import BaseModel, Field, ConfigDict

class AgentSpec(BaseModel):
    """Declarative specification for an Agent."""
    
    name: str = Field(..., description="The name of the agent")
    description: str = Field(..., description="A description of what the agent does")
    prompt_template: Path = Field(..., description="Path to the system prompt template file")
    response_model: Type[BaseModel] = Field(..., description="The Pydantic model for structured output")
    input_model: Optional[Type[BaseModel]] = Field(None, description="Optional Pydantic model for structured input. If provided, input fields will be injected into the prompt.")
    tools: List[str] = Field(default_factory=list, description="List of tool names to enable for this agent")
    model_config: Dict[str, Any] = Field(default_factory=dict, description="Configuration for the LLM (model, temp, etc)")
    max_loops: int = Field(default=5, description="Maximum number of tool execution loops allowed")

    model_config = ConfigDict(arbitrary_types_allowed=True)

