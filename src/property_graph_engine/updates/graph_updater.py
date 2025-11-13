"""
Graph Updater

Applies graph diffs to the database with atomic operations,
transaction management, and conflict resolution.
"""

import time
from typing import Any, Dict, List, Optional, Set

from property_graph_engine.changes.changeset import ChangeSet
from property_graph_engine.cpg.code_property_graph import CodePropertyGraph
from property_graph_engine.cpg.cpg_generator import CPGGenerator
from property_graph_engine.storage.graph_db import GraphDB
from property_graph_engine.updates.graph_differ import GraphDiffer
from property_graph_engine.updates.update_operations import (
    EdgeUpdate,
    GraphDiff,
    NodeUpdate,
    UpdateResult,
    UpdateType,
)


class GraphUpdater:
    """
    Applies incremental updates to a Code Property Graph.

    Provides atomic operations, transaction management, and conflict resolution
    to maintain consistency and referential integrity.
    """

    def __init__(self, db: GraphDB, cpg_generator: Optional[CPGGenerator] = None):
        """
        Initialize the graph updater.

        Args:
            db: Graph database instance
            cpg_generator: Optional CPG generator for re-analysis
        """
        self.db = db
        self.cpg_generator = cpg_generator or CPGGenerator()
        self.differ = GraphDiffer()

    def apply_incremental_update(
        self,
        changeset: ChangeSet,
        new_analysis: Optional[Dict[str, CodePropertyGraph]] = None,
    ) -> UpdateResult:
        """
        Apply incremental updates based on a changeset.

        Args:
            changeset: ChangeSet from change detection
            new_analysis: Dict mapping function IDs to new CPGs

        Returns:
            UpdateResult with operation statistics
        """
        start_time = time.time()
        operations_applied = 0
        nodes_affected = 0
        edges_affected = 0

        try:
            # Begin transaction
            with self.db._conn:
                # Process each affected function
                for func_change in changeset.affected_functions:
                    function_id = func_change.function_id

                    # Get new CPG for this function
                    if new_analysis and function_id in new_analysis:
                        new_cpg = new_analysis[function_id]
                    else:
                        # Re-analyze if not provided
                        new_cpg = self._reanalyze_function(func_change)

                    # Get old CPG from database
                    old_cpg = self._get_function_cpg(function_id)

                    # Compute diff
                    diff = self.differ.compute_function_diff(function_id, old_cpg, new_cpg)

                    # Apply the diff
                    result = self._apply_diff(diff)
                    operations_applied += result.operations_applied
                    nodes_affected += result.nodes_affected
                    edges_affected += result.edges_affected

                # Handle conflict resolution
                self._resolve_conflicts(changeset)

            elapsed_time = time.time() - start_time

            return UpdateResult(
                success=True,
                operations_applied=operations_applied,
                nodes_affected=nodes_affected,
                edges_affected=edges_affected,
                elapsed_time=elapsed_time,
            )

        except Exception as e:
            elapsed_time = time.time() - start_time
            return UpdateResult(
                success=False,
                operations_applied=operations_applied,
                nodes_affected=nodes_affected,
                edges_affected=edges_affected,
                elapsed_time=elapsed_time,
                error_message=str(e),
                rollback_performed=True,
            )

    def _apply_diff(self, diff: GraphDiff) -> UpdateResult:
        """
        Apply a graph diff to the database.

        Args:
            diff: GraphDiff to apply

        Returns:
            UpdateResult with statistics
        """
        if diff.is_empty():
            return UpdateResult(success=True)

        operations_applied = 0
        nodes_affected = 0
        edges_affected = 0

        # Delete edges first (to avoid referential integrity issues)
        for edge_update in diff.edges_to_delete:
            self._delete_edge(edge_update)
            operations_applied += 1
            edges_affected += 1

        # Delete nodes
        for node_update in diff.nodes_to_delete:
            self._delete_node(node_update)
            operations_applied += 1
            nodes_affected += 1

        # Add nodes
        for node_update in diff.nodes_to_add:
            self._add_node(node_update)
            operations_applied += 1
            nodes_affected += 1

        # Update nodes
        for node_update in diff.nodes_to_update:
            self._update_node(node_update)
            operations_applied += 1
            nodes_affected += 1

        # Add edges
        for edge_update in diff.edges_to_add:
            self._add_edge(edge_update)
            operations_applied += 1
            edges_affected += 1

        # Update edges
        for edge_update in diff.edges_to_update:
            self._update_edge(edge_update)
            operations_applied += 1
            edges_affected += 1

        return UpdateResult(
            success=True,
            operations_applied=operations_applied,
            nodes_affected=nodes_affected,
            edges_affected=edges_affected,
        )

    def delete_subgraph(self, node_ids: Set[str]) -> UpdateResult:
        """
        Delete a subgraph atomically.

        Args:
            node_ids: Set of node IDs to delete

        Returns:
            UpdateResult with statistics
        """
        start_time = time.time()

        try:
            with self.db._conn:
                # Find and delete all incident edges
                edges_deleted = 0
                for node_id in node_ids:
                    # Delete outgoing edges
                    self.db._cursor.execute(
                        """
                        DELETE FROM edges
                        WHERE source_id = ? OR target_id = ?
                        """,
                        (node_id, node_id),
                    )
                    edges_deleted += self.db._cursor.rowcount

                # Delete nodes
                placeholders = ",".join("?" * len(node_ids))
                self.db._cursor.execute(
                    f"DELETE FROM nodes WHERE id IN ({placeholders})",
                    list(node_ids),
                )
                nodes_deleted = len(node_ids)

                elapsed_time = time.time() - start_time

                return UpdateResult(
                    success=True,
                    operations_applied=nodes_deleted + edges_deleted,
                    nodes_affected=nodes_deleted,
                    edges_affected=edges_deleted,
                    elapsed_time=elapsed_time,
                )

        except Exception as e:
            return UpdateResult(
                success=False,
                error_message=str(e),
                rollback_performed=True,
                elapsed_time=time.time() - start_time,
            )

    def insert_subgraph(self, cpg: CodePropertyGraph) -> UpdateResult:
        """
        Insert a new subgraph atomically.

        Args:
            cpg: Code Property Graph to insert

        Returns:
            UpdateResult with statistics
        """
        # Create a diff representing all additions
        diff = self.differ._diff_new_graph(cpg)

        # Apply the diff
        return self._apply_diff(diff)

    def update_edges(self, old_source: str, old_target: str, new_target: str) -> UpdateResult:
        """
        Update edges by redirecting connections.

        Args:
            old_source: Source node ID
            old_target: Old target node ID
            new_target: New target node ID

        Returns:
            UpdateResult with statistics
        """
        start_time = time.time()

        try:
            with self.db._conn:
                self.db._cursor.execute(
                    """
                    UPDATE edges
                    SET target_id = ?
                    WHERE source_id = ? AND target_id = ?
                    """,
                    (new_target, old_source, old_target),
                )

                edges_updated = self.db._cursor.rowcount
                elapsed_time = time.time() - start_time

                return UpdateResult(
                    success=True,
                    operations_applied=edges_updated,
                    edges_affected=edges_updated,
                    elapsed_time=elapsed_time,
                )

        except Exception as e:
            return UpdateResult(
                success=False,
                error_message=str(e),
                rollback_performed=True,
                elapsed_time=time.time() - start_time,
            )

    def _add_node(self, node_update: NodeUpdate):
        """Add a node to the database."""
        self.db.add_node(
            node_id=node_update.node_id,
            node_type=node_update.node_type,
            properties=node_update.properties,
        )

    def _delete_node(self, node_update: NodeUpdate):
        """Delete a node from the database."""
        # Delete associated edges first
        self.db._cursor.execute(
            "DELETE FROM edges WHERE source_id = ? OR target_id = ?",
            (node_update.node_id, node_update.node_id),
        )

        # Delete the node
        self.db._cursor.execute("DELETE FROM nodes WHERE id = ?", (node_update.node_id,))

    def _update_node(self, node_update: NodeUpdate):
        """Update a node's properties."""
        # Update properties in database
        import json

        self.db._cursor.execute(
            """
            UPDATE nodes
            SET properties = ?
            WHERE id = ?
            """,
            (json.dumps(node_update.properties), node_update.node_id),
        )

    def _add_edge(self, edge_update: EdgeUpdate):
        """Add an edge to the database."""
        self.db.add_edge(
            source_id=edge_update.source_id,
            target_id=edge_update.target_id,
            edge_type=edge_update.edge_type,
            properties=edge_update.properties,
        )

    def _delete_edge(self, edge_update: EdgeUpdate):
        """Delete an edge from the database."""
        self.db._cursor.execute(
            """
            DELETE FROM edges
            WHERE source_id = ? AND target_id = ? AND type = ?
            """,
            (edge_update.source_id, edge_update.target_id, edge_update.edge_type),
        )

    def _update_edge(self, edge_update: EdgeUpdate):
        """Update an edge's properties."""
        import json

        self.db._cursor.execute(
            """
            UPDATE edges
            SET properties = ?
            WHERE source_id = ? AND target_id = ? AND type = ?
            """,
            (
                json.dumps(edge_update.properties),
                edge_update.source_id,
                edge_update.target_id,
                edge_update.edge_type,
            ),
        )

    def _get_function_cpg(self, function_id: str) -> Optional[CodePropertyGraph]:
        """
        Get the CPG for a function from the database.

        Args:
            function_id: Function identifier

        Returns:
            CodePropertyGraph or None if not found
        """
        # Query nodes belonging to this function
        nodes = self.db.query_nodes({"function_id": function_id})

        if not nodes:
            return None

        # Create a CPG from the nodes
        cpg = CodePropertyGraph()

        # Add nodes to CPG
        for node in nodes:
            cpg.add_node(node)

        # Query edges between these nodes
        node_ids = {node.id for node in nodes}
        all_edges = self.db.get_all_edges()

        for edge in all_edges:
            if edge.source in node_ids and edge.target in node_ids:
                cpg.add_edge(edge)

        return cpg

    def _reanalyze_function(self, func_change) -> CodePropertyGraph:
        """
        Re-analyze a function to generate its CPG.

        Args:
            func_change: FunctionChange object

        Returns:
            New CodePropertyGraph for the function
        """
        # This is a simplified version - in practice, would need to
        # parse the new code and generate CPG
        # For now, return empty CPG as placeholder
        return CodePropertyGraph()

    def _resolve_conflicts(self, changeset: ChangeSet):
        """
        Resolve conflicts caused by changes.

        Handles cases like:
        - Function deletions requiring call edge updates
        - Function renames requiring caller updates
        - Cascading changes

        Args:
            changeset: ChangeSet containing changes
        """
        # Handle deleted functions
        for func_change in changeset.affected_functions:
            if func_change.change_type.value == "deleted":
                # Find all call edges targeting this function
                self.db._cursor.execute(
                    """
                    SELECT id, source_id, target_id
                    FROM edges
                    WHERE type = 'CALL' AND target_id LIKE ?
                    """,
                    (f"%{func_change.name}%",),
                )

                # Delete these call edges (callers now call non-existent function)
                for row in self.db._cursor.fetchall():
                    self.db._cursor.execute("DELETE FROM edges WHERE id = ?", (row[0],))

        # Handle renamed functions
        for func_change in changeset.affected_functions:
            if func_change.signature_changed:
                # Update call edges if signature changed
                # This would require more sophisticated analysis
                pass
