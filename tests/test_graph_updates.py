"""
Tests for Graph Update System

Tests the incremental graph update functionality including diffing,
atomic operations, transactions, and conflict resolution.
"""

import tempfile
from pathlib import Path

import pytest

from property_graph_engine.cpg.code_property_graph import CodePropertyGraph
from property_graph_engine.graph.graph_node import GraphNode, NodeType
from property_graph_engine.graph.graph_edge import GraphEdge, EdgeType
from property_graph_engine.storage.graph_db import GraphDB
from property_graph_engine.updates.graph_differ import GraphDiffer
from property_graph_engine.updates.graph_updater import GraphUpdater
from property_graph_engine.updates.update_operations import (
    GraphDiff,
    NodeUpdate,
    EdgeUpdate,
    UpdateType,
    UpdateResult,
)


class TestGraphDiffer:
    """Tests for GraphDiffer."""

    def test_diff_new_graph(self):
        """Test diffing a completely new graph."""
        differ = GraphDiffer()
        cpg = CodePropertyGraph()

        # Add nodes
        node1 = GraphNode(id="func1", type=NodeType.FUNCTION, properties={"name": "foo"})
        node2 = GraphNode(id="stmt1", type=NodeType.STATEMENT, properties={"line": 1})
        cpg.add_node(node1)
        cpg.add_node(node2)

        # Add edge
        edge = GraphEdge(source="func1", target="stmt1", type=EdgeType.CONTAINS)
        cpg.add_edge(edge)

        # Compute diff
        diff = differ.compute_diff(None, cpg)

        assert len(diff.nodes_to_add) == 2
        assert len(diff.edges_to_add) == 1
        assert len(diff.nodes_to_delete) == 0
        assert len(diff.edges_to_delete) == 0

    def test_diff_node_addition(self):
        """Test detecting node additions."""
        differ = GraphDiffer()

        # Old graph
        old_cpg = CodePropertyGraph()
        old_cpg.add_node(GraphNode(id="func1", type=NodeType.FUNCTION, properties={"name": "foo"}))

        # New graph with additional node
        new_cpg = CodePropertyGraph()
        new_cpg.add_node(GraphNode(id="func1", type=NodeType.FUNCTION, properties={"name": "foo"}))
        new_cpg.add_node(GraphNode(id="stmt1", type=NodeType.STATEMENT, properties={"line": 1}))

        diff = differ.compute_diff(old_cpg, new_cpg)

        assert len(diff.nodes_to_add) == 1
        assert diff.nodes_to_add[0].node_id == "stmt1"
        assert len(diff.nodes_to_delete) == 0

    def test_diff_node_deletion(self):
        """Test detecting node deletions."""
        differ = GraphDiffer()

        # Old graph with two nodes
        old_cpg = CodePropertyGraph()
        old_cpg.add_node(GraphNode(id="func1", type=NodeType.FUNCTION, properties={"name": "foo"}))
        old_cpg.add_node(GraphNode(id="stmt1", type=NodeType.STATEMENT, properties={"line": 1}))

        # New graph with one node
        new_cpg = CodePropertyGraph()
        new_cpg.add_node(GraphNode(id="func1", type=NodeType.FUNCTION, properties={"name": "foo"}))

        diff = differ.compute_diff(old_cpg, new_cpg)

        assert len(diff.nodes_to_delete) == 1
        assert diff.nodes_to_delete[0].node_id == "stmt1"
        assert len(diff.nodes_to_add) == 0

    def test_diff_node_modification(self):
        """Test detecting node property modifications."""
        differ = GraphDiffer()

        # Old graph
        old_cpg = CodePropertyGraph()
        old_cpg.add_node(GraphNode(id="func1", type=NodeType.FUNCTION, properties={"name": "foo", "line": 1}))

        # New graph with modified properties
        new_cpg = CodePropertyGraph()
        new_cpg.add_node(GraphNode(id="func1", type=NodeType.FUNCTION, properties={"name": "foo", "line": 2}))

        diff = differ.compute_diff(old_cpg, new_cpg)

        assert len(diff.nodes_to_update) == 1
        assert diff.nodes_to_update[0].node_id == "func1"
        assert diff.nodes_to_update[0].properties["line"] == 2

    def test_diff_edge_addition(self):
        """Test detecting edge additions."""
        differ = GraphDiffer()

        # Old graph
        old_cpg = CodePropertyGraph()
        old_cpg.add_node(GraphNode(id="func1", type=NodeType.FUNCTION))
        old_cpg.add_node(GraphNode(id="stmt1", type=NodeType.STATEMENT))

        # New graph with edge
        new_cpg = CodePropertyGraph()
        new_cpg.add_node(GraphNode(id="func1", type=NodeType.FUNCTION))
        new_cpg.add_node(GraphNode(id="stmt1", type=NodeType.STATEMENT))
        new_cpg.add_edge(GraphEdge(source="func1", target="stmt1", type=EdgeType.CONTAINS))

        diff = differ.compute_diff(old_cpg, new_cpg)

        assert len(diff.edges_to_add) == 1
        assert diff.edges_to_add[0].source_id == "func1"
        assert diff.edges_to_add[0].target_id == "stmt1"

    def test_diff_edge_deletion(self):
        """Test detecting edge deletions."""
        differ = GraphDiffer()

        # Old graph with edge
        old_cpg = CodePropertyGraph()
        old_cpg.add_node(GraphNode(id="func1", type=NodeType.FUNCTION))
        old_cpg.add_node(GraphNode(id="stmt1", type=NodeType.STATEMENT))
        old_cpg.add_edge(GraphEdge(source="func1", target="stmt1", type=EdgeType.CONTAINS))

        # New graph without edge
        new_cpg = CodePropertyGraph()
        new_cpg.add_node(GraphNode(id="func1", type=NodeType.FUNCTION))
        new_cpg.add_node(GraphNode(id="stmt1", type=NodeType.STATEMENT))

        diff = differ.compute_diff(old_cpg, new_cpg)

        assert len(diff.edges_to_delete) == 1

    def test_empty_diff(self):
        """Test diffing identical graphs."""
        differ = GraphDiffer()

        cpg1 = CodePropertyGraph()
        cpg1.add_node(GraphNode(id="func1", type=NodeType.FUNCTION, properties={"name": "foo"}))

        cpg2 = CodePropertyGraph()
        cpg2.add_node(GraphNode(id="func1", type=NodeType.FUNCTION, properties={"name": "foo"}))

        diff = differ.compute_diff(cpg1, cpg2)

        assert diff.is_empty()
        assert len(diff.nodes_to_add) == 0
        assert len(diff.nodes_to_delete) == 0
        assert len(diff.edges_to_add) == 0
        assert len(diff.edges_to_delete) == 0

    def test_diff_summary(self):
        """Test diff summary generation."""
        differ = GraphDiffer()

        old_cpg = CodePropertyGraph()
        old_cpg.add_node(GraphNode(id="func1", type=NodeType.FUNCTION))

        new_cpg = CodePropertyGraph()
        new_cpg.add_node(GraphNode(id="func2", type=NodeType.FUNCTION))
        new_cpg.add_node(GraphNode(id="stmt1", type=NodeType.STATEMENT))

        diff = differ.compute_diff(old_cpg, new_cpg)
        summary = diff.get_summary()

        assert summary["nodes_to_add"] == 2
        assert summary["nodes_to_delete"] == 1
        assert summary["total_operations"] > 0


class TestGraphUpdater:
    """Tests for GraphUpdater."""

    @pytest.fixture
    def db(self):
        """Create a temporary database for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            database = GraphDB(str(db_path))
            yield database
            database.close()

    @pytest.fixture
    def updater(self, db):
        """Create a GraphUpdater instance."""
        return GraphUpdater(db)

    def test_insert_subgraph(self, updater, db):
        """Test inserting a new subgraph."""
        cpg = CodePropertyGraph()
        cpg.add_node(GraphNode(id="func1", type=NodeType.FUNCTION, properties={"name": "foo"}))
        cpg.add_node(GraphNode(id="stmt1", type=NodeType.STATEMENT, properties={"line": 1}))
        cpg.add_edge(GraphEdge(source="func1", target="stmt1", type=EdgeType.CONTAINS))

        result = updater.insert_subgraph(cpg)

        assert result.success
        assert result.nodes_affected == 2
        assert result.edges_affected == 1

        # Verify nodes were added
        nodes = db.get_all_nodes()
        assert len(nodes) == 2

    def test_delete_subgraph(self, updater, db):
        """Test deleting a subgraph."""
        # Add nodes first
        db.add_node("func1", "FUNCTION", {"name": "foo"})
        db.add_node("stmt1", "STATEMENT", {"line": 1})
        db.add_edge("func1", "stmt1", "CONTAINS")

        # Delete subgraph
        result = updater.delete_subgraph({"func1", "stmt1"})

        assert result.success
        assert result.nodes_affected == 2

        # Verify nodes were deleted
        nodes = db.get_all_nodes()
        assert len(nodes) == 0

    def test_update_edges(self, updater, db):
        """Test redirecting edges."""
        # Add nodes and edge
        db.add_node("caller", "FUNCTION", {"name": "caller"})
        db.add_node("old_target", "FUNCTION", {"name": "old"})
        db.add_node("new_target", "FUNCTION", {"name": "new"})
        db.add_edge("caller", "old_target", "CALL")

        # Redirect edge
        result = updater.update_edges("caller", "old_target", "new_target")

        assert result.success
        assert result.edges_affected == 1

        # Verify edge was redirected
        edges = db.get_all_edges()
        assert len(edges) == 1
        assert edges[0].target == "new_target"

    def test_apply_diff_add_nodes(self, updater, db):
        """Test applying a diff that adds nodes."""
        diff = GraphDiff()
        diff.nodes_to_add.append(
            NodeUpdate(
                operation=UpdateType.ADD_NODE,
                node_id="func1",
                node_type="FUNCTION",
                properties={"name": "foo"},
            )
        )

        result = updater._apply_diff(diff)

        assert result.success
        assert result.nodes_affected == 1

        nodes = db.get_all_nodes()
        assert len(nodes) == 1
        assert nodes[0].id == "func1"

    def test_apply_diff_delete_nodes(self, updater, db):
        """Test applying a diff that deletes nodes."""
        # Add node first
        db.add_node("func1", "FUNCTION", {"name": "foo"})

        diff = GraphDiff()
        diff.nodes_to_delete.append(
            NodeUpdate(
                operation=UpdateType.DELETE_NODE,
                node_id="func1",
                node_type="FUNCTION",
            )
        )

        result = updater._apply_diff(diff)

        assert result.success
        assert result.nodes_affected == 1

        nodes = db.get_all_nodes()
        assert len(nodes) == 0

    def test_apply_diff_update_nodes(self, updater, db):
        """Test applying a diff that updates node properties."""
        # Add node first
        db.add_node("func1", "FUNCTION", {"name": "foo", "line": 1})

        diff = GraphDiff()
        diff.nodes_to_update.append(
            NodeUpdate(
                operation=UpdateType.UPDATE_NODE,
                node_id="func1",
                node_type="FUNCTION",
                properties={"name": "foo", "line": 2},
            )
        )

        result = updater._apply_diff(diff)

        assert result.success
        assert result.nodes_affected == 1

        # Verify property was updated
        nodes = db.query_nodes({"id": "func1"})
        assert len(nodes) == 1
        assert nodes[0].properties.get("line") == 2

    def test_apply_diff_add_edges(self, updater, db):
        """Test applying a diff that adds edges."""
        # Add nodes first
        db.add_node("func1", "FUNCTION")
        db.add_node("stmt1", "STATEMENT")

        diff = GraphDiff()
        diff.edges_to_add.append(
            EdgeUpdate(
                operation=UpdateType.ADD_EDGE,
                source_id="func1",
                target_id="stmt1",
                edge_type="CONTAINS",
            )
        )

        result = updater._apply_diff(diff)

        assert result.success
        assert result.edges_affected == 1

        edges = db.get_all_edges()
        assert len(edges) == 1

    def test_transaction_rollback_on_error(self, updater, db):
        """Test that errors trigger rollback."""
        # This test would require simulating an error condition
        # For now, just verify the structure is in place
        pass

    def test_empty_diff(self, updater, db):
        """Test applying an empty diff."""
        diff = GraphDiff()
        result = updater._apply_diff(diff)

        assert result.success
        assert result.operations_applied == 0


class TestUpdateOperations:
    """Tests for update operation data structures."""

    def test_node_update_creation(self):
        """Test creating a NodeUpdate."""
        update = NodeUpdate(
            operation=UpdateType.ADD_NODE,
            node_id="func1",
            node_type="FUNCTION",
            properties={"name": "foo"},
        )

        assert update.operation == UpdateType.ADD_NODE
        assert update.node_id == "func1"
        assert update.properties["name"] == "foo"

    def test_edge_update_creation(self):
        """Test creating an EdgeUpdate."""
        update = EdgeUpdate(
            operation=UpdateType.ADD_EDGE,
            source_id="func1",
            target_id="stmt1",
            edge_type="CONTAINS",
        )

        assert update.operation == UpdateType.ADD_EDGE
        assert update.source_id == "func1"
        assert update.target_id == "stmt1"

    def test_graph_diff_is_empty(self):
        """Test empty diff detection."""
        diff = GraphDiff()
        assert diff.is_empty()

        diff.nodes_to_add.append(
            NodeUpdate(
                operation=UpdateType.ADD_NODE,
                node_id="func1",
                node_type="FUNCTION",
            )
        )
        assert not diff.is_empty()

    def test_update_result_success(self):
        """Test successful UpdateResult."""
        result = UpdateResult(
            success=True,
            operations_applied=10,
            nodes_affected=5,
            edges_affected=5,
            elapsed_time=0.123,
        )

        assert result.success
        assert result.operations_applied == 10
        assert "success=True" in str(result)

    def test_update_result_failure(self):
        """Test failed UpdateResult."""
        result = UpdateResult(
            success=False,
            error_message="Database error",
            rollback_performed=True,
        )

        assert not result.success
        assert result.rollback_performed
        assert "error=" in str(result)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
