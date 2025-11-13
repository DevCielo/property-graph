"""
Graph node representation for CFG, PDG, and Call Graph.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional

from property_graph_engine.ast.ast_node import SourceLocation


class NodeType(str, Enum):
    """Types of nodes in various graphs."""

    # Control Flow Graph nodes
    ENTRY = "entry"
    EXIT = "exit"
    BASIC_BLOCK = "basic_block"
    BRANCH = "branch"
    LOOP_HEADER = "loop_header"
    LOOP_BODY = "loop_body"
    EXCEPTION_HANDLER = "exception_handler"

    # Program Dependence Graph nodes
    STATEMENT = "statement"
    VARIABLE_DEF = "variable_def"
    VARIABLE_USE = "variable_use"

    # Call Graph nodes
    FUNCTION = "function"
    CALL_SITE = "call_site"


@dataclass
class GraphNode:
    """
    Represents a node in a program analysis graph.

    Attributes:
        id: Unique identifier for the node
        type: Type of the node
        code_location: Source location information
        metadata: Additional node-specific data
    """

    id: str
    type: NodeType
    code_location: Optional[SourceLocation] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __hash__(self):
        """Make nodes hashable for use in sets and dicts."""
        return hash(self.id)

    def __eq__(self, other):
        """Compare nodes by their ID."""
        if not isinstance(other, GraphNode):
            return False
        return self.id == other.id

    def __repr__(self):
        """String representation for debugging."""
        return f"GraphNode(id='{self.id}', type={self.type.value})"

    def to_dict(self) -> Dict[str, Any]:
        """Convert node to dictionary representation."""
        result = {
            "id": self.id,
            "type": self.type.value,
            "metadata": self.metadata,
        }

        if self.code_location:
            result["code_location"] = self.code_location.to_dict()

        return result
