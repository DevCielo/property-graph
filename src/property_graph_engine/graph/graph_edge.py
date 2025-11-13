"""
Graph edge representation for CFG, PDG, and Call Graph.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict


class EdgeType(str, Enum):
    """Types of edges in various graphs."""

    # Control Flow edges
    CONTROL_FLOW = "control_flow"
    TRUE_BRANCH = "true_branch"
    FALSE_BRANCH = "false_branch"
    UNCONDITIONAL = "unconditional"
    LOOP_BACK = "loop_back"
    EXCEPTION = "exception"
    BREAK = "break"
    CONTINUE = "continue"
    RETURN = "return"

    # Data Dependence edges
    DATA_DEPENDENCY = "data_dependency"
    DEF_USE = "def_use"
    USE_DEF = "use_def"

    # Call Graph edges
    CALLS = "calls"
    CALLED_BY = "called_by"


@dataclass
class GraphEdge:
    """
    Represents an edge in a program analysis graph.

    Attributes:
        source_id: ID of the source node
        target_id: ID of the target node
        edge_type: Type of the edge
        metadata: Additional edge-specific data
    """

    source_id: str
    target_id: str
    edge_type: EdgeType
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __repr__(self):
        """String representation for debugging."""
        return f"GraphEdge({self.source_id} --{self.edge_type.value}--> {self.target_id})"

    def to_dict(self) -> Dict[str, Any]:
        """Convert edge to dictionary representation."""
        return {
            "source_id": self.source_id,
            "target_id": self.target_id,
            "edge_type": self.edge_type.value,
            "metadata": self.metadata,
        }
