"""
Base graph class for all program analysis graphs.
"""

from collections import defaultdict
from typing import Dict, List, Optional, Set

from property_graph_engine.graph.graph_edge import EdgeType, GraphEdge
from property_graph_engine.graph.graph_node import GraphNode


class BaseGraph:
    """
    Base class for program analysis graphs using adjacency list representation.

    This class provides common functionality for CFG, PDG, and Call Graphs.
    """

    def __init__(self, name: str = "unnamed"):
        """
        Initialize an empty graph.

        Args:
            name: Name/identifier for this graph
        """
        self.name = name
        self.nodes: Dict[str, GraphNode] = {}
        self.edges: List[GraphEdge] = []
        # Adjacency lists for efficient traversal
        self._outgoing: Dict[str, List[GraphEdge]] = defaultdict(list)
        self._incoming: Dict[str, List[GraphEdge]] = defaultdict(list)

    def add_node(self, node: GraphNode) -> None:
        """
        Add a node to the graph.

        Args:
            node: The node to add
        """
        self.nodes[node.id] = node

    def add_edge(self, edge: GraphEdge) -> None:
        """
        Add an edge to the graph.

        Args:
            edge: The edge to add
        """
        self.edges.append(edge)
        self._outgoing[edge.source_id].append(edge)
        self._incoming[edge.target_id].append(edge)

    def get_node(self, node_id: str) -> Optional[GraphNode]:
        """
        Get a node by ID.

        Args:
            node_id: The ID of the node

        Returns:
            The node, or None if not found
        """
        return self.nodes.get(node_id)

    def get_successors(self, node_id: str) -> List[GraphNode]:
        """
        Get all successor nodes.

        Args:
            node_id: The ID of the node

        Returns:
            List of successor nodes
        """
        successors = []
        for edge in self._outgoing.get(node_id, []):
            if edge.target_id in self.nodes:
                successors.append(self.nodes[edge.target_id])
        return successors

    def get_predecessors(self, node_id: str) -> List[GraphNode]:
        """
        Get all predecessor nodes.

        Args:
            node_id: The ID of the node

        Returns:
            List of predecessor nodes
        """
        predecessors = []
        for edge in self._incoming.get(node_id, []):
            if edge.source_id in self.nodes:
                predecessors.append(self.nodes[edge.source_id])
        return predecessors

    def get_outgoing_edges(self, node_id: str) -> List[GraphEdge]:
        """
        Get all outgoing edges from a node.

        Args:
            node_id: The ID of the node

        Returns:
            List of outgoing edges
        """
        return self._outgoing.get(node_id, [])

    def get_incoming_edges(self, node_id: str) -> List[GraphEdge]:
        """
        Get all incoming edges to a node.

        Args:
            node_id: The ID of the node

        Returns:
            List of incoming edges
        """
        return self._incoming.get(node_id, [])

    def get_edges_by_type(self, edge_type: EdgeType) -> List[GraphEdge]:
        """
        Get all edges of a specific type.

        Args:
            edge_type: The type of edges to retrieve

        Returns:
            List of edges of the specified type
        """
        return [edge for edge in self.edges if edge.edge_type == edge_type]

    def get_nodes_by_type(self, node_type) -> List[GraphNode]:
        """
        Get all nodes of a specific type.

        Args:
            node_type: The type of nodes to retrieve

        Returns:
            List of nodes of the specified type
        """
        return [node for node in self.nodes.values() if node.type == node_type]

    def get_entry_nodes(self) -> List[GraphNode]:
        """
        Get all entry nodes (nodes with no predecessors).

        Returns:
            List of entry nodes
        """
        return [node for node_id, node in self.nodes.items() if not self._incoming.get(node_id)]

    def get_exit_nodes(self) -> List[GraphNode]:
        """
        Get all exit nodes (nodes with no successors).

        Returns:
            List of exit nodes
        """
        return [node for node_id, node in self.nodes.items() if not self._outgoing.get(node_id)]

    def to_dict(self) -> Dict:
        """
        Convert graph to dictionary representation.

        Returns:
            Dictionary with nodes and edges
        """
        return {
            "name": self.name,
            "nodes": [node.to_dict() for node in self.nodes.values()],
            "edges": [edge.to_dict() for edge in self.edges],
        }

    def __len__(self) -> int:
        """Return the number of nodes in the graph."""
        return len(self.nodes)

    def __repr__(self) -> str:
        """String representation for debugging."""
        return f"{self.__class__.__name__}(name='{self.name}', nodes={len(self.nodes)}, edges={len(self.edges)})"
