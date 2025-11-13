"""
Partition Manager for Distributed Graph Storage.

Manages graph partitions across worker nodes using module-based
partitioning and consistent hashing.
"""

import logging
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field
import time

from property_graph_engine.cluster.consistent_hash import ConsistentHashRing, Node

logger = logging.getLogger(__name__)


@dataclass
class PartitionMetadata:
    """Metadata about a graph partition."""

    partition_id: str
    module_prefix: str
    node_ids: List[str] = field(default_factory=list)  # Nodes storing this partition
    node_count: int = 0
    edge_count: int = 0
    size_bytes: int = 0
    last_updated: float = 0.0
    is_hot: bool = False  # Hot partitions get replicated

    def to_dict(self) -> Dict:
        return {
            "partition_id": self.partition_id,
            "module_prefix": self.module_prefix,
            "node_ids": self.node_ids,
            "node_count": self.node_count,
            "edge_count": self.edge_count,
            "size_bytes": self.size_bytes,
            "last_updated": self.last_updated,
            "is_hot": self.is_hot,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "PartitionMetadata":
        return cls(**data)


class PartitionManager:
    """
    Manages graph partitions across distributed worker nodes.

    Strategy:
    1. Partition graph by module/package hierarchy
    2. Use consistent hashing to assign partitions to nodes
    3. Replicate hot partitions for availability
    4. Track partition metadata for query routing
    """

    def __init__(
        self,
        hash_ring: ConsistentHashRing,
        partition_size_threshold: int = 500000,
        hot_partition_threshold: int = 1000,  # Access count
    ):
        """
        Initialize partition manager.

        Args:
            hash_ring: Consistent hash ring for node assignment
            partition_size_threshold: Max nodes per partition
            hot_partition_threshold: Access count to mark as hot
        """
        self.hash_ring = hash_ring
        self.partition_size_threshold = partition_size_threshold
        self.hot_partition_threshold = hot_partition_threshold

        # Map partition_id -> PartitionMetadata
        self.partitions: Dict[str, PartitionMetadata] = {}

        # Track partition access counts for hot detection
        self.access_counts: Dict[str, int] = {}

        # Map file_path -> partition_id for fast lookup
        self.file_to_partition: Dict[str, str] = {}

    def get_partition_id(self, file_path: str) -> str:
        """
        Get partition ID for a file based on module hierarchy.

        Args:
            file_path: Path to source file

        Returns:
            Partition ID (e.g., "src/auth", "lib/database")
        """
        if file_path in self.file_to_partition:
            return self.file_to_partition[file_path]

        # Extract module prefix (e.g., "src/auth" from "src/auth/login.py")
        parts = Path(file_path).parts

        # Use first 2 path components as module
        if len(parts) >= 2:
            partition_id = "/".join(parts[:2])
        elif len(parts) == 1:
            partition_id = parts[0]
        else:
            partition_id = "root"

        self.file_to_partition[file_path] = partition_id
        return partition_id

    def assign_partition(self, partition_id: str) -> List[Node]:
        """
        Assign a partition to worker node(s) using consistent hashing.

        Args:
            partition_id: Partition identifier

        Returns:
            List of nodes assigned to this partition (primary + replicas)
        """
        # Check if partition already exists
        if partition_id in self.partitions:
            metadata = self.partitions[partition_id]
            # Return existing nodes
            return [
                self.hash_ring.nodes[node_id]
                for node_id in metadata.node_ids
                if node_id in self.hash_ring.nodes
            ]

        # Use consistent hashing to find nodes
        num_replicas = 2 if self.is_hot_partition(partition_id) else 1
        nodes = self.hash_ring.get_nodes(partition_id, count=num_replicas)

        # Create partition metadata
        metadata = PartitionMetadata(
            partition_id=partition_id,
            module_prefix=partition_id,
            node_ids=[node.node_id for node in nodes],
            last_updated=time.time(),
        )

        self.partitions[partition_id] = metadata

        logger.info(
            f"Assigned partition {partition_id} to nodes: "
            f"{[n.node_id for n in nodes]}"
        )

        return nodes

    def is_hot_partition(self, partition_id: str) -> bool:
        """
        Check if a partition is hot (frequently accessed).

        Args:
            partition_id: Partition to check

        Returns:
            True if partition is hot
        """
        # Check access count (primary indicator)
        return self.access_counts.get(partition_id, 0) >= self.hot_partition_threshold

    def record_access(self, partition_id: str) -> None:
        """
        Record an access to a partition for hot detection.

        Args:
            partition_id: Partition that was accessed
        """
        self.access_counts[partition_id] = self.access_counts.get(partition_id, 0) + 1

        # Update hot status
        if partition_id in self.partitions:
            was_hot = self.partitions[partition_id].is_hot
            is_hot = self.is_hot_partition(partition_id)

            if not was_hot and is_hot:
                # Partition became hot, add replica
                logger.info(f"Partition {partition_id} became hot, adding replica")
                self._add_replica(partition_id)

            self.partitions[partition_id].is_hot = is_hot

    def _add_replica(self, partition_id: str) -> None:
        """
        Add a replica for a hot partition.

        Args:
            partition_id: Partition to replicate
        """
        if partition_id not in self.partitions:
            return

        metadata = self.partitions[partition_id]

        # Get next available node
        nodes = self.hash_ring.get_nodes(partition_id, count=len(metadata.node_ids) + 1)

        # Add new node if different from existing
        new_nodes = [n for n in nodes if n.node_id not in metadata.node_ids]
        if new_nodes:
            metadata.node_ids.append(new_nodes[0].node_id)
            logger.info(
                f"Added replica for partition {partition_id} on node {new_nodes[0].node_id}"
            )

    def get_partition_nodes(self, partition_id: str) -> List[Node]:
        """
        Get all nodes storing a partition.

        Args:
            partition_id: Partition to look up

        Returns:
            List of nodes storing this partition
        """
        if partition_id not in self.partitions:
            # Assign on-demand
            return self.assign_partition(partition_id)

        metadata = self.partitions[partition_id]
        nodes = []

        for node_id in metadata.node_ids:
            if node_id in self.hash_ring.nodes:
                node = self.hash_ring.nodes[node_id]
                if node.is_alive:
                    nodes.append(node)

        # If no alive nodes, reassign
        if not nodes:
            logger.warning(
                f"No alive nodes for partition {partition_id}, reassigning"
            )
            nodes = self.assign_partition(partition_id)

        return nodes

    def get_partitions_for_node(self, node_id: str) -> List[str]:
        """
        Get all partitions assigned to a node.

        Args:
            node_id: Node to query

        Returns:
            List of partition IDs
        """
        return [
            pid
            for pid, metadata in self.partitions.items()
            if node_id in metadata.node_ids
        ]

    def update_partition_stats(
        self, partition_id: str, node_count: int, edge_count: int, size_bytes: int
    ) -> None:
        """
        Update partition statistics.

        Args:
            partition_id: Partition to update
            node_count: Number of nodes in partition
            edge_count: Number of edges in partition
            size_bytes: Size in bytes
        """
        if partition_id not in self.partitions:
            self.assign_partition(partition_id)

        metadata = self.partitions[partition_id]
        metadata.node_count = node_count
        metadata.edge_count = edge_count
        metadata.size_bytes = size_bytes
        metadata.last_updated = time.time()

        # Check if partition needs splitting
        if node_count > self.partition_size_threshold:
            logger.warning(
                f"Partition {partition_id} exceeds threshold "
                f"({node_count} > {self.partition_size_threshold}), "
                f"consider splitting"
            )

    def rebalance(self, node_id: Optional[str] = None) -> Dict[str, List[str]]:
        """
        Rebalance partitions after node addition/removal.

        Args:
            node_id: Specific node to rebalance (None = all)

        Returns:
            Dictionary mapping partition_id to new node_ids
        """
        changes = {}

        # Get partitions to rebalance
        if node_id:
            partitions_to_check = self.get_partitions_for_node(node_id)
        else:
            partitions_to_check = list(self.partitions.keys())

        for partition_id in partitions_to_check:
            # Recalculate node assignment
            num_replicas = 2 if self.is_hot_partition(partition_id) else 1
            new_nodes = self.hash_ring.get_nodes(partition_id, count=num_replicas)
            new_node_ids = [n.node_id for n in new_nodes]

            old_node_ids = self.partitions[partition_id].node_ids

            # Check if assignment changed
            if set(new_node_ids) != set(old_node_ids):
                changes[partition_id] = new_node_ids
                self.partitions[partition_id].node_ids = new_node_ids

                logger.info(
                    f"Rebalanced partition {partition_id}: "
                    f"{old_node_ids} -> {new_node_ids}"
                )

        return changes

    def get_stats(self) -> Dict:
        """
        Get partition manager statistics.

        Returns:
            Dictionary with statistics
        """
        total_nodes = sum(p.node_count for p in self.partitions.values())
        total_edges = sum(p.edge_count for p in self.partitions.values())
        total_size = sum(p.size_bytes for p in self.partitions.values())
        hot_partitions = sum(1 for p in self.partitions.values() if p.is_hot)

        # Calculate partition distribution across nodes
        node_partition_counts = {}
        for metadata in self.partitions.values():
            for node_id in metadata.node_ids:
                node_partition_counts[node_id] = (
                    node_partition_counts.get(node_id, 0) + 1
                )

        return {
            "total_partitions": len(self.partitions),
            "hot_partitions": hot_partitions,
            "total_nodes": total_nodes,
            "total_edges": total_edges,
            "total_size_bytes": total_size,
            "avg_nodes_per_partition": (
                total_nodes / len(self.partitions) if self.partitions else 0
            ),
            "avg_edges_per_partition": (
                total_edges / len(self.partitions) if self.partitions else 0
            ),
            "partitions_per_node": node_partition_counts,
        }

    def __repr__(self) -> str:
        stats = self.get_stats()
        return (
            f"PartitionManager("
            f"partitions={stats['total_partitions']}, "
            f"hot={stats['hot_partitions']}, "
            f"nodes={stats['total_nodes']}, "
            f"edges={stats['total_edges']})"
        )
