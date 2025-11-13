"""
Query executor for CPG queries.

Executes parsed queries against a GraphDB instance using graph traversal algorithms.
"""

from collections import deque
from typing import Any, Dict, List, Optional, Set

from property_graph_engine.query.query_parser import (
    EdgePattern,
    MatchQuery,
    NodePattern,
    PathQuery,
)
from property_graph_engine.storage.graph_db import GraphDB


class QueryExecutor:
    """
    Executes queries against a GraphDB.

    Supports:
    - Pattern matching with filtering
    - Path finding (BFS/DFS)
    - Property-based node selection
    """

    def __init__(self, db: GraphDB):
        """
        Initialize query executor.

        Args:
            db: GraphDB instance to query
        """
        self.db = db

    def execute_path_query(self, query: PathQuery) -> List[List[Dict[str, Any]]]:
        """
        Execute a path-finding query.

        Args:
            query: PathQuery object

        Returns:
            List of paths, where each path is a list of nodes
        """
        # Find start nodes matching FROM pattern
        start_nodes = self._find_matching_nodes(query.from_pattern)

        if not start_nodes:
            return []

        # Find end nodes matching TO pattern
        end_nodes = self._find_matching_nodes(query.to_pattern)
        end_node_ids = {node["id"] for node in end_nodes}

        if not end_node_ids:
            return []

        # Find paths from each start node to any end node
        all_paths = []
        for start_node in start_nodes:
            paths = self._find_paths_bfs(
                start_node["id"],
                end_node_ids,
                max_hops=query.max_hops,
                edge_types=query.edge_types,
            )
            all_paths.extend(paths)

        return all_paths

    def execute_match_query(self, query: MatchQuery) -> List[Dict[str, Any]]:
        """
        Execute a pattern matching query.

        Args:
            query: MatchQuery object

        Returns:
            List of result dictionaries with matched variables
        """
        results = []

        for node_a_pattern, edge_pattern, node_b_pattern in query.patterns:
            # Find nodes matching first pattern
            matching_nodes_a = self._find_matching_nodes(node_a_pattern)

            if not matching_nodes_a:
                continue

            # If no edge pattern, just return matching nodes
            if edge_pattern is None or node_b_pattern is None:
                for node in matching_nodes_a:
                    result = {node_a_pattern.variable: node}
                    results.append(result)
                continue

            # Find connected nodes matching the pattern
            for node_a in matching_nodes_a:
                # Convert direction format from EdgePattern to GraphDB
                direction_map = {"out": "outgoing", "in": "incoming", "both": "both"}
                db_direction = direction_map.get(edge_pattern.direction, "outgoing")

                # Get neighbors
                neighbors = self.db.get_neighbors(
                    node_a["id"],
                    edge_type=edge_pattern.edge_type,
                    direction=db_direction,
                )

                # Filter neighbors by pattern
                for neighbor in neighbors:
                    if self._node_matches_pattern(neighbor, node_b_pattern):
                        result = {
                            node_a_pattern.variable: node_a,
                            node_b_pattern.variable: neighbor,
                        }
                        results.append(result)

        # Filter results by return variables
        if query.return_vars:
            filtered_results = []
            for result in results:
                filtered_result = {
                    var: result[var] for var in query.return_vars if var in result
                }
                if filtered_result:
                    filtered_results.append(filtered_result)
            return filtered_results

        return results

    def _find_matching_nodes(self, pattern: NodePattern) -> List[Dict[str, Any]]:
        """Find all nodes matching a pattern."""
        # Start with all nodes of the specified type
        if pattern.node_type:
            nodes = self.db.query_nodes(node_type=pattern.node_type.lower())
        else:
            # If no type specified, we need to query all nodes
            # This could be expensive, so we limit it
            nodes = self.db.query_nodes(limit=10000)

        # Apply property filters
        if pattern.properties:
            nodes = [n for n in nodes if self._node_matches_pattern(n, pattern)]

        return nodes

    def _node_matches_pattern(self, node: Dict[str, Any], pattern: NodePattern) -> bool:
        """Check if a node matches a pattern."""
        # Check node type
        if pattern.node_type and node.get("type") != pattern.node_type.lower():
            return False

        # Check properties
        for prop_name, constraint in pattern.properties.items():
            node_value = node.get(prop_name)

            if isinstance(constraint, dict):
                operator = constraint.get("operator")
                expected_value = constraint.get("value")

                if operator == "equals":
                    if node_value != expected_value:
                        return False

                elif operator == "contains":
                    if not node_value or expected_value not in str(node_value):
                        return False

                elif operator == ">":
                    if not node_value or node_value <= expected_value:
                        return False

                elif operator == "<":
                    if not node_value or node_value >= expected_value:
                        return False

                elif operator == ">=":
                    if not node_value or node_value < expected_value:
                        return False

                elif operator == "<=":
                    if not node_value or node_value > expected_value:
                        return False

            else:
                # Direct equality
                if node_value != constraint:
                    return False

        return True

    def _find_paths_bfs(
        self,
        start_id: str,
        end_ids: Set[str],
        max_hops: Optional[int] = None,
        edge_types: Optional[List[str]] = None,
    ) -> List[List[Dict[str, Any]]]:
        """
        Find all paths from start to any end node using BFS.

        Args:
            start_id: Starting node ID
            end_ids: Set of target node IDs
            max_hops: Maximum number of hops (None for unlimited)
            edge_types: List of edge types to follow (None for all types)

        Returns:
            List of paths, where each path is a list of node dictionaries
        """
        if max_hops is None:
            max_hops = 10  # Default max to prevent infinite loops

        paths = []
        queue = deque([(start_id, [start_id], 0)])  # (current_id, path, hops)
        visited = set()

        while queue:
            current_id, path, hops = queue.popleft()

            # Check if we've reached a target
            if current_id in end_ids:
                # Convert path of IDs to path of nodes
                node_path = [self.db.get_node(nid) for nid in path]
                node_path = [n for n in node_path if n]  # Filter out None
                if node_path:
                    paths.append(node_path)
                continue

            # Stop if max hops reached
            if hops >= max_hops:
                continue

            # Mark as visited for this path
            visited.add((current_id, hops))

            # Get neighbors
            if edge_types:
                neighbors = []
                for edge_type in edge_types:
                    neighbors.extend(
                        self.db.get_neighbors(current_id, edge_type=edge_type)
                    )
            else:
                neighbors = self.db.get_neighbors(current_id)

            # Add neighbors to queue
            for neighbor in neighbors:
                neighbor_id = neighbor["id"]

                # Avoid cycles in the current path
                if neighbor_id not in path:
                    new_path = path + [neighbor_id]
                    queue.append((neighbor_id, new_path, hops + 1))

        return paths

    def __repr__(self):
        return f"QueryExecutor(db={self.db})"
