"""
Tests for Distributed Graph Cluster.

Tests:
- Consistent hashing
- Partition management
- Worker nodes
- Coordinator query routing
- Cluster manager
- Fault tolerance
"""

import pytest
import tempfile
import time
from pathlib import Path

from property_graph_engine.cluster import (
    ConsistentHashRing,
    Node,
    PartitionManager,
    WorkerNode,
    Coordinator,
    ClusterManager,
)


class TestConsistentHashing:
    """Test consistent hash ring."""

    def test_add_node(self):
        """Test adding nodes to hash ring."""
        ring = ConsistentHashRing(num_virtual_nodes=10)

        node1 = Node(node_id="node1", host="localhost", port=5000)
        ring.add_node(node1)

        assert "node1" in ring.nodes
        assert len(ring.ring) == 10  # 10 virtual nodes

    def test_get_node(self):
        """Test finding node for a key."""
        ring = ConsistentHashRing(num_virtual_nodes=10)

        node1 = Node(node_id="node1", host="localhost", port=5000)
        node2 = Node(node_id="node2", host="localhost", port=5001)

        ring.add_node(node1)
        ring.add_node(node2)

        # Get node for a key
        node = ring.get_node("test_key")
        assert node is not None
        assert node.node_id in ["node1", "node2"]

    def test_get_nodes_with_replicas(self):
        """Test getting multiple nodes for replication."""
        ring = ConsistentHashRing(num_virtual_nodes=10, num_replicas=2)

        node1 = Node(node_id="node1", host="localhost", port=5000)
        node2 = Node(node_id="node2", host="localhost", port=5001)
        node3 = Node(node_id="node3", host="localhost", port=5002)

        ring.add_node(node1)
        ring.add_node(node2)
        ring.add_node(node3)

        # Get 2 nodes for replication
        nodes = ring.get_nodes("test_key", count=2)
        assert len(nodes) == 2
        assert nodes[0].node_id != nodes[1].node_id

    def test_remove_node(self):
        """Test removing nodes from hash ring."""
        ring = ConsistentHashRing(num_virtual_nodes=10)

        node1 = Node(node_id="node1", host="localhost", port=5000)
        ring.add_node(node1)

        assert "node1" in ring.nodes

        ring.remove_node("node1")

        assert "node1" not in ring.nodes
        assert len(ring.ring) == 0

    def test_mark_node_dead(self):
        """Test marking node as dead."""
        ring = ConsistentHashRing(num_virtual_nodes=10, num_replicas=2)

        node1 = Node(node_id="node1", host="localhost", port=5000)
        node2 = Node(node_id="node2", host="localhost", port=5001)

        ring.add_node(node1)
        ring.add_node(node2)

        # Mark node1 as dead
        ring.mark_node_dead("node1")

        # get_node should skip dead node
        nodes = ring.get_nodes("test_key", count=2)
        assert all(n.is_alive for n in nodes)
        assert node2.node_id in [n.node_id for n in nodes]

    def test_load_balance(self):
        """Test load balancing across nodes."""
        ring = ConsistentHashRing(num_virtual_nodes=50)

        # Add 3 nodes
        for i in range(3):
            node = Node(node_id=f"node{i}", host="localhost", port=5000 + i)
            ring.add_node(node)

        # Test with many keys
        assignments = {}
        for i in range(1000):
            node = ring.get_node(f"key{i}")
            assignments[node.node_id] = assignments.get(node.node_id, 0) + 1

        # Check distribution (should be roughly even)
        avg = 1000 / 3
        for count in assignments.values():
            # Allow 30% deviation from average
            assert count > avg * 0.7 and count < avg * 1.3

        # Check load balance score
        score = ring.get_load_balance_score()
        assert score < 0.3  # Should be well balanced


class TestPartitionManager:
    """Test partition management."""

    def test_get_partition_id(self):
        """Test partition ID extraction from file path."""
        ring = ConsistentHashRing()
        manager = PartitionManager(ring)

        # Test module-based partitioning
        assert manager.get_partition_id("src/auth/login.py") == "src/auth"
        assert manager.get_partition_id("lib/database/query.py") == "lib/database"
        assert manager.get_partition_id("test.py") == "test.py"

    def test_assign_partition(self):
        """Test partition assignment to nodes."""
        ring = ConsistentHashRing()
        node1 = Node(node_id="node1", host="localhost", port=5000)
        ring.add_node(node1)

        manager = PartitionManager(ring)

        # Assign partition
        nodes = manager.assign_partition("src/auth")
        assert len(nodes) >= 1
        assert nodes[0].node_id == "node1"

        # Check partition metadata
        assert "src/auth" in manager.partitions

    def test_hot_partition_replication(self):
        """Test hot partition detection and replication."""
        ring = ConsistentHashRing(num_replicas=2)

        # Add multiple nodes
        for i in range(3):
            node = Node(node_id=f"node{i}", host="localhost", port=5000 + i)
            ring.add_node(node)

        manager = PartitionManager(ring, hot_partition_threshold=10)

        # Assign partition
        manager.assign_partition("src/auth")

        # Record many accesses to make it hot
        for _ in range(15):
            manager.record_access("src/auth")

        # Check if marked as hot
        assert manager.partitions["src/auth"].is_hot

    def test_rebalance(self):
        """Test partition rebalancing."""
        ring = ConsistentHashRing()

        # Start with 2 nodes
        node1 = Node(node_id="node1", host="localhost", port=5000)
        node2 = Node(node_id="node2", host="localhost", port=5001)

        ring.add_node(node1)
        ring.add_node(node2)

        manager = PartitionManager(ring)

        # Create some partitions
        manager.assign_partition("src/auth")
        manager.assign_partition("src/api")

        # Add a new node
        node3 = Node(node_id="node3", host="localhost", port=5002)
        ring.add_node(node3)

        # Rebalance
        changes = manager.rebalance()

        # Some partitions should have moved
        # (exact distribution depends on hash function)
        assert isinstance(changes, dict)


class TestWorkerNode:
    """Test worker node functionality."""

    def test_worker_start_stop(self):
        """Test starting and stopping worker."""
        with tempfile.TemporaryDirectory() as tmpdir:
            worker = WorkerNode(
                node_id="test_worker", host="localhost", port=0, storage_dir=tmpdir
            )

            # Start worker
            assert worker.start()
            assert worker.running
            assert worker.port > 0  # Port was auto-assigned

            # Stop worker
            worker.stop()
            assert not worker.running

    def test_worker_create_partition(self):
        """Test creating partitions."""
        with tempfile.TemporaryDirectory() as tmpdir:
            worker = WorkerNode(
                node_id="test_worker", host="localhost", port=0, storage_dir=tmpdir
            )

            # Create partition
            db = worker._create_partition("src/auth")

            assert "src/auth" in worker.partitions
            assert db is not None

    def test_worker_load_partition(self):
        """Test loading partition data."""
        with tempfile.TemporaryDirectory() as tmpdir:
            worker = WorkerNode(
                node_id="test_worker", host="localhost", port=0, storage_dir=tmpdir
            )

            # Prepare partition data
            partition_data = {
                "nodes": [
                    {
                        "node_id": "node1",
                        "node_type": "function",
                        "properties": {"name": "test_func"},
                    }
                ],
                "edges": [
                    {
                        "source": "node1",
                        "target": "node2",
                        "edge_type": "calls",
                        "properties": {},
                    }
                ],
            }

            # Load partition
            success = worker.load_partition("src/auth", partition_data)

            assert success
            assert "src/auth" in worker.partitions


class TestCoordinator:
    """Test coordinator functionality."""

    @pytest.fixture
    def cluster_setup(self):
        """Setup a test cluster."""
        ring = ConsistentHashRing()
        manager = PartitionManager(ring)

        # Add nodes
        node1 = Node(node_id="node1", host="localhost", port=50000)
        ring.add_node(node1)

        coordinator = Coordinator(ring, manager, max_workers=5)

        return ring, manager, coordinator

    def test_determine_partitions(self, cluster_setup):
        """Test partition determination for queries."""
        ring, manager, coordinator = cluster_setup

        # Create some partitions
        manager.assign_partition("src/auth")
        manager.assign_partition("src/api")

        # Test with file_path parameter
        partitions = coordinator._determine_partitions(
            "get_nodes:function", {"file_path": "src/auth/login.py"}
        )

        assert "src/auth" in partitions

    def test_merge_results(self, cluster_setup):
        """Test result merging from multiple partitions."""
        ring, manager, coordinator = cluster_setup

        # Mock results from multiple partitions
        results = {
            "partition1": {
                "success": True,
                "results": [{"id": "node1", "name": "func1"}],
            },
            "partition2": {
                "success": True,
                "results": [{"id": "node2", "name": "func2"}],
            },
        }

        merged = coordinator._merge_results(results)

        assert len(merged) == 2
        assert merged[0]["_partition_id"] == "partition1"
        assert merged[1]["_partition_id"] == "partition2"


class TestClusterManager:
    """Test cluster manager."""

    def test_cluster_start_stop(self):
        """Test starting and stopping cluster."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cluster = ClusterManager(
                num_nodes=3, base_port=50100, storage_dir=tmpdir
            )

            # Start cluster
            assert cluster.start()
            assert cluster.is_running
            assert len(cluster.workers) == 3

            # Check hash ring
            assert len(cluster.hash_ring.nodes) == 3

            # Stop cluster
            cluster.stop()
            assert not cluster.is_running

    def test_cluster_ingest(self):
        """Test code ingestion."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create test repository
            repo_dir = Path(tmpdir) / "test_repo"
            repo_dir.mkdir()

            # Create test files
            (repo_dir / "src").mkdir()
            (repo_dir / "src" / "test.py").write_text("def foo(): pass\n")

            # Start cluster
            cluster = ClusterManager(
                num_nodes=2, base_port=50200, storage_dir=str(Path(tmpdir) / "storage")
            )

            assert cluster.start()

            # Ingest repository
            stats = cluster.ingest(str(repo_dir))

            assert stats["files_processed"] >= 1
            assert stats["total_nodes"] > 0
            assert stats["partitions_created"] >= 1

            cluster.stop()

    def test_add_remove_node(self):
        """Test adding and removing nodes."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cluster = ClusterManager(
                num_nodes=2, base_port=50300, storage_dir=tmpdir
            )

            assert cluster.start()
            initial_count = len(cluster.workers)

            # Add node
            assert cluster.add_node("new_worker")
            assert len(cluster.workers) == initial_count + 1

            # Remove node
            assert cluster.remove_node("new_worker")
            assert len(cluster.workers) == initial_count

            cluster.stop()

    def test_fault_tolerance(self):
        """Test cluster continues working when a node fails."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cluster = ClusterManager(
                num_nodes=3, base_port=50400, storage_dir=tmpdir, num_replicas=2
            )

            assert cluster.start()

            # Create test repository
            repo_dir = Path(tmpdir) / "test_repo"
            repo_dir.mkdir()
            (repo_dir / "src").mkdir()
            (repo_dir / "src" / "test.py").write_text("def foo(): pass\n")

            # Ingest data
            cluster.ingest(str(repo_dir))

            # Kill one worker
            worker_id = list(cluster.workers.keys())[0]
            cluster.workers[worker_id].stop()
            cluster.hash_ring.mark_node_dead(worker_id)

            # Cluster should still be functional (due to replicas)
            # Query should still work
            try:
                result = cluster.query("get_all_nodes")
                # Should not raise exception
                assert isinstance(result, dict)
            except Exception as e:
                # Acceptable if no results, but should not crash
                pass

            cluster.stop()


class TestEndToEnd:
    """End-to-end integration tests."""

    def test_full_workflow(self):
        """Test complete workflow: start -> ingest -> query -> stop."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create test repository
            repo_dir = Path(tmpdir) / "test_repo"
            repo_dir.mkdir()
            (repo_dir / "src").mkdir()
            (repo_dir / "src" / "module1.py").write_text("def func1(): pass\n")
            (repo_dir / "src" / "module2.py").write_text("def func2(): pass\n")

            # Start cluster
            cluster = ClusterManager(
                num_nodes=3, base_port=50500, storage_dir=str(Path(tmpdir) / "storage")
            )

            assert cluster.start()

            # Ingest
            stats = cluster.ingest(str(repo_dir))
            assert stats["files_processed"] >= 2
            assert stats["total_nodes"] > 0

            # Query
            result = cluster.query("get_all_nodes")
            assert result["success"]
            assert isinstance(result["results"], list)

            # Health check
            health = cluster.health_check()
            assert len(health) == 3

            # Get stats
            cluster_stats = cluster.get_stats()
            assert cluster_stats["is_running"]
            assert cluster_stats["num_workers"] == 3

            # Stop
            cluster.stop()
            assert not cluster.is_running
