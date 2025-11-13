"""
Graph Differ

Computes minimal diffs between old and new CPG states.
Uses graph isomorphism algorithms to identify unchanged subgraphs.
"""

from typing import Any, Dict, List, Optional, Set, Tuple

from property_graph_engine.cpg.code_property_graph import CodePropertyGraph
from property_graph_engine.graph.graph_node import GraphNode
from property_graph_engine.graph.graph_edge import GraphEdge
from property_graph_engine.updates.update_operations import (
    EdgeUpdate,
    GraphDiff,
    NodeUpdate,
    UpdateType,
)


class GraphDiffer:
    """
    Computes diffs between old and new CPG states.

    Uses node matching based on stable identifiers (file path, function name, etc.)
    to identify corresponding nodes between versions.
    """

    def __init__(self):
        """Initialize the graph differ."""
        pass

    def compute_diff(
        self,
        old_graph: Optional[CodePropertyGraph],
        new_graph: CodePropertyGraph,
        scope: Optional[Set[str]] = None,
    ) -> GraphDiff:
        """
        Compute the minimal diff between old and new graphs.

        Args:
            old_graph: Previous graph state (None if new function)
            new_graph: New graph state
            scope: Optional set of node IDs to limit diff scope

        Returns:
            GraphDiff containing all necessary update operations
        """
        diff = GraphDiff()

        # If no old graph, everything is new
        if old_graph is None:
            return self._diff_new_graph(new_graph, scope)

        # Build node mappings for comparison
        old_nodes = self._build_node_map(old_graph, scope)
        new_nodes = self._build_node_map(new_graph, scope)

        # Find node changes
        self._diff_nodes(old_nodes, new_nodes, diff)

        # Find edge changes
        self._diff_edges(old_graph, new_graph, diff, scope)

        return diff

    def _diff_new_graph(
        self, graph: CodePropertyGraph, scope: Optional[Set[str]] = None
    ) -> GraphDiff:
        """Create a diff for a completely new graph."""
        diff = GraphDiff()

        # Add all nodes
        for node in graph.get_all_nodes():
            node_id = node["id"]
            if scope and node_id not in scope:
                continue

            node_type = node.get("type", "unknown")
            node_props = {k: v for k, v in node.items() if k not in ["id", "type"]}

            diff.nodes_to_add.append(
                NodeUpdate(
                    operation=UpdateType.ADD_NODE,
                    node_id=node_id,
                    node_type=node_type,
                    properties=node_props,
                )
            )
            diff.affected_node_ids.add(node_id)

        # Add all edges
        for edge in graph.get_all_edges():
            source = edge["source"]
            target = edge["target"]
            if scope and (source not in scope or target not in scope):
                continue

            edge_type = edge.get("type", "unknown")
            edge_props = {k: v for k, v in edge.items() if k not in ["source", "target", "type"]}

            diff.edges_to_add.append(
                EdgeUpdate(
                    operation=UpdateType.ADD_EDGE,
                    source_id=source,
                    target_id=target,
                    edge_type=edge_type,
                    properties=edge_props,
                )
            )

        return diff

    def _build_node_map(
        self, graph: CodePropertyGraph, scope: Optional[Set[str]] = None
    ) -> Dict[str, Dict[str, Any]]:
        """Build a map of node ID to node for quick lookup."""
        nodes = {}
        for node in graph.get_all_nodes():
            node_id = node["id"]
            if scope is None or node_id in scope:
                nodes[node_id] = node
        return nodes

    def _diff_nodes(
        self, old_nodes: Dict[str, Dict[str, Any]], new_nodes: Dict[str, Dict[str, Any]], diff: GraphDiff
    ):
        """Compute node differences."""
        old_ids = set(old_nodes.keys())
        new_ids = set(new_nodes.keys())

        # Nodes to delete
        deleted_ids = old_ids - new_ids
        for node_id in deleted_ids:
            old_node = old_nodes[node_id]
            node_type = old_node.get("type", "unknown")
            old_props = {k: v for k, v in old_node.items() if k not in ["id", "type"]}

            diff.nodes_to_delete.append(
                NodeUpdate(
                    operation=UpdateType.DELETE_NODE,
                    node_id=node_id,
                    node_type=node_type,
                    old_properties=old_props,
                )
            )
            diff.affected_node_ids.add(node_id)

        # Nodes to add
        added_ids = new_ids - old_ids
        for node_id in added_ids:
            new_node = new_nodes[node_id]
            node_type = new_node.get("type", "unknown")
            new_props = {k: v for k, v in new_node.items() if k not in ["id", "type"]}

            diff.nodes_to_add.append(
                NodeUpdate(
                    operation=UpdateType.ADD_NODE,
                    node_id=node_id,
                    node_type=node_type,
                    properties=new_props,
                )
            )
            diff.affected_node_ids.add(node_id)

        # Nodes to update (existing nodes with changed properties)
        common_ids = old_ids & new_ids
        for node_id in common_ids:
            old_node = old_nodes[node_id]
            new_node = new_nodes[node_id]

            old_props = {k: v for k, v in old_node.items() if k not in ["id", "type"]}
            new_props = {k: v for k, v in new_node.items() if k not in ["id", "type"]}

            # Check if properties changed
            if self._properties_changed(old_props, new_props):
                node_type = new_node.get("type", "unknown")
                diff.nodes_to_update.append(
                    NodeUpdate(
                        operation=UpdateType.UPDATE_NODE,
                        node_id=node_id,
                        node_type=node_type,
                        properties=new_props,
                        old_properties=old_props,
                    )
                )
                diff.affected_node_ids.add(node_id)

    def _diff_edges(
        self,
        old_graph: CodePropertyGraph,
        new_graph: CodePropertyGraph,
        diff: GraphDiff,
        scope: Optional[Set[str]] = None,
    ):
        """Compute edge differences."""
        # Build edge maps for comparison
        old_edges = self._build_edge_map(old_graph, scope)
        new_edges = self._build_edge_map(new_graph, scope)

        old_edge_keys = set(old_edges.keys())
        new_edge_keys = set(new_edges.keys())

        # Edges to delete
        deleted_keys = old_edge_keys - new_edge_keys
        for edge_key in deleted_keys:
            old_edge = old_edges[edge_key]
            source = old_edge["source"]
            target = old_edge["target"]
            edge_type = old_edge.get("type", "unknown")

            diff.edges_to_delete.append(
                EdgeUpdate(
                    operation=UpdateType.DELETE_EDGE,
                    edge_id=edge_key,
                    source_id=source,
                    target_id=target,
                    edge_type=edge_type,
                )
            )

        # Edges to add
        added_keys = new_edge_keys - old_edge_keys
        for edge_key in added_keys:
            new_edge = new_edges[edge_key]
            source = new_edge["source"]
            target = new_edge["target"]
            edge_type = new_edge.get("type", "unknown")
            edge_props = {k: v for k, v in new_edge.items() if k not in ["source", "target", "type"]}

            diff.edges_to_add.append(
                EdgeUpdate(
                    operation=UpdateType.ADD_EDGE,
                    source_id=source,
                    target_id=target,
                    edge_type=edge_type,
                    properties=edge_props,
                )
            )

        # Edges to update (same endpoints, different properties)
        common_keys = old_edge_keys & new_edge_keys
        for edge_key in common_keys:
            old_edge = old_edges[edge_key]
            new_edge = new_edges[edge_key]

            old_props = {k: v for k, v in old_edge.items() if k not in ["source", "target", "type"]}
            new_props = {k: v for k, v in new_edge.items() if k not in ["source", "target", "type"]}

            if self._properties_changed(old_props, new_props):
                source = new_edge["source"]
                target = new_edge["target"]
                edge_type = new_edge.get("type", "unknown")

                diff.edges_to_update.append(
                    EdgeUpdate(
                        operation=UpdateType.UPDATE_EDGE,
                        edge_id=edge_key,
                        source_id=source,
                        target_id=target,
                        edge_type=edge_type,
                        properties=new_props,
                    )
                )

    def _build_edge_map(
        self, graph: CodePropertyGraph, scope: Optional[Set[str]] = None
    ) -> Dict[str, Dict[str, Any]]:
        """Build a map of edge key to edge for comparison."""
        edges = {}
        for edge in graph.get_all_edges():
            source = edge["source"]
            target = edge["target"]
            if scope is None or (source in scope and target in scope):
                # Use (source, target, type) as key for uniqueness
                edge_type = edge.get("type", "unknown")
                key = f"{source}:{target}:{edge_type}"
                edges[key] = edge
        return edges

    def _properties_changed(self, old_props: Dict[str, Any], new_props: Dict[str, Any]) -> bool:
        """Check if properties have changed."""
        # Compare keys
        if set(old_props.keys()) != set(new_props.keys()):
            return True

        # Compare values
        for key in old_props:
            if old_props[key] != new_props.get(key):
                return True

        return False

    def compute_function_diff(
        self,
        function_id: str,
        old_graph: Optional[CodePropertyGraph],
        new_graph: CodePropertyGraph,
    ) -> GraphDiff:
        """
        Compute diff for a specific function's subgraph.

        Args:
            function_id: Function identifier
            old_graph: Previous graph state
            new_graph: New graph state

        Returns:
            GraphDiff scoped to the function
        """
        # Get all nodes belonging to this function
        scope = self._get_function_scope(new_graph, function_id)

        if old_graph:
            old_scope = self._get_function_scope(old_graph, function_id)
            scope = scope | old_scope

        return self.compute_diff(old_graph, new_graph, scope)

    def _get_function_scope(self, graph: CodePropertyGraph, function_id: str) -> Set[str]:
        """Get all node IDs belonging to a function."""
        scope = set()

        # Find the function node
        for node in graph.get_all_nodes():
            # Check if this node belongs to the function
            if node.id == function_id or node.properties.get("function_id") == function_id:
                scope.add(node.id)

        return scope
