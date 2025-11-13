"""
Graph Update Operations

Data structures for representing changes to be applied to a CPG.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set


class UpdateType(str, Enum):
    """Types of graph update operations."""

    ADD_NODE = "add_node"
    DELETE_NODE = "delete_node"
    UPDATE_NODE = "update_node"
    ADD_EDGE = "add_edge"
    DELETE_EDGE = "delete_edge"
    UPDATE_EDGE = "update_edge"


@dataclass
class NodeUpdate:
    """Represents an update to a graph node."""

    operation: UpdateType
    node_id: str
    node_type: Optional[str] = None
    properties: Dict[str, Any] = field(default_factory=dict)
    old_properties: Dict[str, Any] = field(default_factory=dict)

    def __repr__(self) -> str:
        return f"NodeUpdate({self.operation.value}, {self.node_id})"


@dataclass
class EdgeUpdate:
    """Represents an update to a graph edge."""

    operation: UpdateType
    edge_id: Optional[str] = None
    source_id: Optional[str] = None
    target_id: Optional[str] = None
    edge_type: Optional[str] = None
    properties: Dict[str, Any] = field(default_factory=dict)
    old_source_id: Optional[str] = None
    old_target_id: Optional[str] = None

    def __repr__(self) -> str:
        if self.operation == UpdateType.DELETE_EDGE:
            return f"EdgeUpdate({self.operation.value}, {self.edge_id})"
        return f"EdgeUpdate({self.operation.value}, {self.source_id} -> {self.target_id})"


@dataclass
class GraphDiff:
    """
    Represents a diff between two graph states.

    Contains all operations needed to transform the old graph into the new graph.
    """

    nodes_to_add: List[NodeUpdate] = field(default_factory=list)
    nodes_to_delete: List[NodeUpdate] = field(default_factory=list)
    nodes_to_update: List[NodeUpdate] = field(default_factory=list)
    edges_to_add: List[EdgeUpdate] = field(default_factory=list)
    edges_to_delete: List[EdgeUpdate] = field(default_factory=list)
    edges_to_update: List[EdgeUpdate] = field(default_factory=list)

    # Statistics
    affected_node_ids: Set[str] = field(default_factory=set)
    affected_function_ids: Set[str] = field(default_factory=set)

    def is_empty(self) -> bool:
        """Check if this diff contains any changes."""
        return (
            not self.nodes_to_add
            and not self.nodes_to_delete
            and not self.nodes_to_update
            and not self.edges_to_add
            and not self.edges_to_delete
            and not self.edges_to_update
        )

    def get_summary(self) -> Dict[str, int]:
        """Get a summary of the diff operations."""
        return {
            "nodes_to_add": len(self.nodes_to_add),
            "nodes_to_delete": len(self.nodes_to_delete),
            "nodes_to_update": len(self.nodes_to_update),
            "edges_to_add": len(self.edges_to_add),
            "edges_to_delete": len(self.edges_to_delete),
            "edges_to_update": len(self.edges_to_update),
            "total_operations": (
                len(self.nodes_to_add)
                + len(self.nodes_to_delete)
                + len(self.nodes_to_update)
                + len(self.edges_to_add)
                + len(self.edges_to_delete)
                + len(self.edges_to_update)
            ),
        }


@dataclass
class UpdateResult:
    """Result of applying a graph update."""

    success: bool
    operations_applied: int = 0
    nodes_affected: int = 0
    edges_affected: int = 0
    elapsed_time: float = 0.0
    error_message: Optional[str] = None
    rollback_performed: bool = False

    def __repr__(self) -> str:
        if self.success:
            return (
                f"UpdateResult(success=True, {self.operations_applied} ops, "
                f"{self.elapsed_time:.4f}s)"
            )
        return f"UpdateResult(success=False, error={self.error_message})"
