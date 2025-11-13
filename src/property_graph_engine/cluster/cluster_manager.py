"""
Cluster Manager for Distributed CPG System.

Manages the entire cluster:
1. Start/stop worker nodes
2. Initialize coordinator
3. Partition and ingest code
4. Monitor cluster health
5. Handle rebalancing
"""

import logging
import time
from pathlib import Path
from typing import Dict, List, Optional
import uuid

from property_graph_engine.cluster.consistent_hash import ConsistentHashRing, Node
from property_graph_engine.cluster.partition_manager import PartitionManager
from property_graph_engine.cluster.worker_node import WorkerNode
from property_graph_engine.cluster.coordinator import Coordinator
from property_graph_engine.cpg.cpg_generator import CPGGenerator
from property_graph_engine.parser import TreeSitterParser

logger = logging.getLogger(__name__)


class ClusterManager:
    """
    Manages a distributed CPG cluster.

    High-level interface for:
    - Cluster initialization
    - Code ingestion with automatic partitioning
    - Query execution
    - Health monitoring
    """

    def __init__(
        self,
        num_nodes: int = 3,
        base_port: int = 50000,
        storage_dir: Optional[str] = None,
        num_replicas: int = 2,
    ):
        """
        Initialize cluster manager.

        Args:
            num_nodes: Number of worker nodes
            base_port: Base port for workers (will use base_port + i)
            storage_dir: Base directory for storage
            num_replicas: Number of replicas per partition
        """
        self.num_nodes = num_nodes
        self.base_port = base_port

        if storage_dir:
            self.storage_dir = Path(storage_dir)
        else:
            self.storage_dir = Path(f"/tmp/cpg_cluster_{uuid.uuid4().hex[:8]}")

        self.storage_dir.mkdir(parents=True, exist_ok=True)

        # Cluster components
        self.hash_ring = ConsistentHashRing(
            num_virtual_nodes=150, num_replicas=num_replicas
        )
        self.partition_manager = PartitionManager(self.hash_ring)
        self.workers: Dict[str, WorkerNode] = {}
        self.coordinator: Optional[Coordinator] = None

        # Code generation
        self.parser = TreeSitterParser()
        self.cpg_generator = CPGGenerator()

        # State
        self.is_running = False

    def start(self) -> bool:
        """
        Start the cluster.

        Returns:
            True if started successfully
        """
        logger.info(f"Starting cluster with {self.num_nodes} nodes")

        try:
            # Start worker nodes
            for i in range(self.num_nodes):
                node_id = f"worker-{i}"
                host = "localhost"
                port = self.base_port + i

                worker = WorkerNode(
                    node_id=node_id,
                    host=host,
                    port=port,
                    storage_dir=str(self.storage_dir / node_id),
                )

                if not worker.start():
                    logger.error(f"Failed to start worker {node_id}")
                    return False

                self.workers[node_id] = worker

                # Add to hash ring
                node = Node(node_id=node_id, host=host, port=port)
                self.hash_ring.add_node(node)

                logger.info(f"Started worker {node_id} on {host}:{port}")

            # Give workers time to stabilize
            time.sleep(0.5)

            # Initialize coordinator
            self.coordinator = Coordinator(
                hash_ring=self.hash_ring,
                partition_manager=self.partition_manager,
                max_workers=self.num_nodes * 2,
            )

            logger.info(f"Coordinator initialized")

            # Initial health check
            health_status = self.coordinator.health_check(force=True)

            alive_nodes = sum(1 for h in health_status.values() if h["is_healthy"])

            logger.info(
                f"Cluster started: {alive_nodes}/{len(self.workers)} nodes healthy"
            )

            self.is_running = True
            return True

        except Exception as e:
            logger.error(f"Failed to start cluster: {e}")
            self.stop()
            return False

    def stop(self) -> None:
        """Stop the cluster."""
        logger.info("Stopping cluster")

        # Stop coordinator
        if self.coordinator:
            self.coordinator.shutdown()

        # Stop all workers
        for node_id, worker in self.workers.items():
            try:
                worker.stop()
                logger.info(f"Stopped worker {node_id}")
            except Exception as e:
                logger.error(f"Error stopping worker {node_id}: {e}")

        self.is_running = False
        logger.info("Cluster stopped")

    def ingest(self, repo_path: str, file_pattern: str = "**/*.py") -> Dict:
        """
        Ingest a codebase into the cluster.

        Args:
            repo_path: Path to repository
            file_pattern: Glob pattern for files to process

        Returns:
            Ingestion statistics
        """
        if not self.is_running:
            raise RuntimeError("Cluster not running")

        logger.info(f"Ingesting repository: {repo_path}")

        start_time = time.time()
        repo_path = Path(repo_path)

        # Find files
        files = list(repo_path.glob(file_pattern))
        logger.info(f"Found {len(files)} files matching {file_pattern}")

        files_processed = 0

        # Partition files by module
        partitions_data = {}  # partition_id -> {file_count: N, files: []}

        for file_path in files:
            try:
                # Get relative path
                relative_path = str(file_path.relative_to(repo_path))

                # Determine partition
                partition_id = self.partition_manager.get_partition_id(relative_path)

                # Initialize partition data
                if partition_id not in partitions_data:
                    partitions_data[partition_id] = {
                        "file_count": 0,
                        "files": [],
                    }

                # Add file to partition
                partitions_data[partition_id]["files"].append(relative_path)
                partitions_data[partition_id]["file_count"] += 1

                files_processed += 1

            except Exception as e:
                logger.error(f"Error processing {file_path}: {e}")

        # Distribute partitions to workers
        logger.info(f"Distributing {len(partitions_data)} partitions to workers")

        for partition_id, data in partitions_data.items():
            # Get worker nodes for this partition
            nodes = self.partition_manager.assign_partition(partition_id)

            for node in nodes:
                worker = self.workers.get(node.node_id)
                if worker:
                    success = worker.load_partition(partition_id, data)
                    if success:
                        logger.info(
                            f"Loaded partition {partition_id} on worker {node.node_id}"
                        )

            # Update partition statistics
            self.partition_manager.update_partition_stats(
                partition_id=partition_id,
                node_count=data["file_count"],  # Use file count as proxy
                edge_count=0,
                size_bytes=0,
            )

        ingestion_time = time.time() - start_time

        stats = {
            "files_total": len(files),
            "files_processed": files_processed,
            "files_failed": 0,
            "total_nodes": files_processed,  # Simplified
            "total_edges": 0,  # Simplified
            "partitions_created": len(partitions_data),
            "ingestion_time": ingestion_time,
            "nodes_per_second": files_processed / ingestion_time if ingestion_time > 0 else 0,
        }

        logger.info(
            f"Ingestion complete: {files_processed} files, "
            f"{len(partitions_data)} partitions, "
            f"{ingestion_time:.2f}s"
        )

        return stats

    def query(self, query: str, parameters: Optional[Dict] = None) -> Dict:
        """
        Execute a distributed query.

        Args:
            query: Query string
            parameters: Query parameters

        Returns:
            Query results
        """
        if not self.is_running or not self.coordinator:
            raise RuntimeError("Cluster not running")

        return self.coordinator.execute_query(query, parameters)

    def health_check(self) -> Dict:
        """
        Check health of all nodes.

        Returns:
            Health status for all nodes
        """
        if not self.coordinator:
            raise RuntimeError("Cluster not running")

        return self.coordinator.health_check(force=True)

    def rebalance(self) -> Dict:
        """
        Rebalance partitions.

        Returns:
            Rebalancing statistics
        """
        if not self.coordinator:
            raise RuntimeError("Cluster not running")

        return self.coordinator.rebalance_partitions()

    def add_node(self, node_id: Optional[str] = None) -> bool:
        """
        Add a new worker node to the cluster.

        Args:
            node_id: Node ID (auto-generated if None)

        Returns:
            True if added successfully
        """
        if not self.is_running:
            raise RuntimeError("Cluster not running")

        if not node_id:
            node_id = f"worker-{len(self.workers)}"

        host = "localhost"
        port = self.base_port + len(self.workers)

        try:
            # Start worker
            worker = WorkerNode(
                node_id=node_id,
                host=host,
                port=port,
                storage_dir=str(self.storage_dir / node_id),
            )

            if not worker.start():
                return False

            self.workers[node_id] = worker

            # Add to hash ring
            node = Node(node_id=node_id, host=host, port=port)
            self.hash_ring.add_node(node)

            logger.info(f"Added worker {node_id} on {host}:{port}")

            # Rebalance
            self.rebalance()

            return True

        except Exception as e:
            logger.error(f"Failed to add node {node_id}: {e}")
            return False

    def remove_node(self, node_id: str) -> bool:
        """
        Remove a worker node from the cluster.

        Args:
            node_id: Node to remove

        Returns:
            True if removed successfully
        """
        if not self.is_running:
            raise RuntimeError("Cluster not running")

        if node_id not in self.workers:
            logger.error(f"Node {node_id} not found")
            return False

        try:
            # Stop worker
            worker = self.workers[node_id]
            worker.stop()

            # Remove from hash ring
            self.hash_ring.remove_node(node_id)

            # Remove from workers
            del self.workers[node_id]

            logger.info(f"Removed worker {node_id}")

            # Rebalance
            self.rebalance()

            return True

        except Exception as e:
            logger.error(f"Failed to remove node {node_id}: {e}")
            return False

    def get_stats(self) -> Dict:
        """
        Get cluster statistics.

        Returns:
            Statistics dictionary
        """
        worker_stats = {
            node_id: worker.get_stats()
            for node_id, worker in self.workers.items()
        }

        coordinator_stats = self.coordinator.get_stats() if self.coordinator else {}

        return {
            "is_running": self.is_running,
            "num_workers": len(self.workers),
            "workers": worker_stats,
            "coordinator": coordinator_stats,
            "storage_dir": str(self.storage_dir),
        }

    def __repr__(self) -> str:
        return (
            f"ClusterManager("
            f"nodes={len(self.workers)}, "
            f"running={self.is_running}, "
            f"partitions={len(self.partition_manager.partitions)})"
        )

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()
