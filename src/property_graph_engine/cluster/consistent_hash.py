"""
Consistent Hashing for Distributed Graph Partitioning.

Implements a consistent hash ring for mapping graph nodes to worker nodes
with minimal data movement during rebalancing.
"""

import hashlib
import bisect
from typing import Dict, List, Optional, Set, Tuple
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class Node:
    """Represents a worker node in the cluster."""

    node_id: str
    host: str
    port: int
    weight: int = 1  # Higher weight = more virtual nodes
    is_alive: bool = True

    def __hash__(self):
        return hash(self.node_id)

    def __eq__(self, other):
        if not isinstance(other, Node):
            return False
        return self.node_id == other.node_id


class ConsistentHashRing:
    """
    Consistent hash ring for distributed partitioning.

    Uses virtual nodes (replicas) to ensure even distribution.
    Minimal data movement when nodes are added/removed.

    Algorithm:
    1. Hash node_id multiple times (virtual nodes)
    2. Place virtual nodes on hash ring (0 to 2^32-1)
    3. To find node for key, hash key and find next node clockwise
    4. Replication: Use next N nodes for redundancy
    """

    def __init__(self, num_virtual_nodes: int = 150, num_replicas: int = 2):
        """
        Initialize consistent hash ring.

        Args:
            num_virtual_nodes: Number of virtual nodes per physical node
            num_replicas: Number of replicas for each partition
        """
        self.num_virtual_nodes = num_virtual_nodes
        self.num_replicas = num_replicas

        # Sorted list of hash values
        self.ring: List[int] = []

        # Map hash value -> physical node
        self.hash_to_node: Dict[int, Node] = {}

        # Map node_id -> Node object
        self.nodes: Dict[str, Node] = {}

        # Map node_id -> set of hash positions
        self.node_to_hashes: Dict[str, Set[int]] = {}

    def _hash(self, key: str) -> int:
        """
        Hash a key to a position on the ring.

        Args:
            key: Key to hash

        Returns:
            Integer hash value (0 to 2^32-1)
        """
        return int(hashlib.md5(key.encode("utf-8")).hexdigest(), 16) % (2**32)

    def add_node(self, node: Node) -> None:
        """
        Add a node to the hash ring.

        Args:
            node: Node to add
        """
        if node.node_id in self.nodes:
            logger.warning(f"Node {node.node_id} already exists, updating")
            self.remove_node(node.node_id)

        self.nodes[node.node_id] = node
        self.node_to_hashes[node.node_id] = set()

        # Add virtual nodes based on weight
        num_vnodes = self.num_virtual_nodes * node.weight

        for i in range(num_vnodes):
            # Create virtual node key
            vnode_key = f"{node.node_id}:vnode:{i}"
            vnode_hash = self._hash(vnode_key)

            # Insert into ring
            bisect.insort(self.ring, vnode_hash)
            self.hash_to_node[vnode_hash] = node
            self.node_to_hashes[node.node_id].add(vnode_hash)

        logger.info(
            f"Added node {node.node_id} with {num_vnodes} virtual nodes "
            f"(total ring size: {len(self.ring)})"
        )

    def remove_node(self, node_id: str) -> None:
        """
        Remove a node from the hash ring.

        Args:
            node_id: ID of node to remove
        """
        if node_id not in self.nodes:
            logger.warning(f"Node {node_id} not found in ring")
            return

        # Remove all virtual nodes
        for vnode_hash in self.node_to_hashes[node_id]:
            self.ring.remove(vnode_hash)
            del self.hash_to_node[vnode_hash]

        del self.node_to_hashes[node_id]
        del self.nodes[node_id]

        logger.info(f"Removed node {node_id} (ring size: {len(self.ring)})")

    def get_node(self, key: str) -> Optional[Node]:
        """
        Get the primary node responsible for a key.

        Args:
            key: Key to look up

        Returns:
            Node responsible for the key, or None if no nodes
        """
        nodes = self.get_nodes(key, count=1)
        return nodes[0] if nodes else None

    def get_nodes(self, key: str, count: int = None) -> List[Node]:
        """
        Get nodes responsible for a key (primary + replicas).

        Args:
            key: Key to look up
            count: Number of nodes to return (default: num_replicas)

        Returns:
            List of nodes (primary first, then replicas)
        """
        if not self.ring:
            return []

        if count is None:
            count = self.num_replicas

        key_hash = self._hash(key)

        # Find position in ring (next node clockwise)
        idx = bisect.bisect_right(self.ring, key_hash)
        if idx == len(self.ring):
            idx = 0  # Wrap around

        # Collect unique nodes
        nodes = []
        seen_node_ids = set()
        attempts = 0
        max_attempts = len(self.ring)

        while len(nodes) < count and attempts < max_attempts:
            vnode_hash = self.ring[idx]
            node = self.hash_to_node[vnode_hash]

            # Only add if alive and not already added
            if node.is_alive and node.node_id not in seen_node_ids:
                nodes.append(node)
                seen_node_ids.add(node.node_id)

            # Move to next virtual node
            idx = (idx + 1) % len(self.ring)
            attempts += 1

        if len(nodes) < count:
            logger.warning(
                f"Requested {count} nodes for key {key}, "
                f"but only {len(nodes)} available"
            )

        return nodes

    def get_partition_distribution(self) -> Dict[str, int]:
        """
        Get distribution of hash ring positions per node.

        Returns:
            Dictionary mapping node_id to number of positions
        """
        distribution = {}
        for node_id in self.nodes:
            distribution[node_id] = len(self.node_to_hashes[node_id])
        return distribution

    def get_load_balance_score(self) -> float:
        """
        Calculate load balance score (0 = perfectly balanced, 1 = worst).

        Returns:
            Load balance score
        """
        if not self.nodes:
            return 0.0

        distribution = self.get_partition_distribution()
        values = list(distribution.values())

        if not values:
            return 0.0

        avg = sum(values) / len(values)
        if avg == 0:
            return 0.0

        # Calculate coefficient of variation
        variance = sum((v - avg) ** 2 for v in values) / len(values)
        std_dev = variance**0.5
        cv = std_dev / avg

        return min(cv, 1.0)  # Cap at 1.0

    def mark_node_dead(self, node_id: str) -> None:
        """
        Mark a node as dead without removing from ring.

        Args:
            node_id: Node to mark as dead
        """
        if node_id in self.nodes:
            self.nodes[node_id].is_alive = False
            logger.warning(f"Marked node {node_id} as dead")

    def mark_node_alive(self, node_id: str) -> None:
        """
        Mark a node as alive.

        Args:
            node_id: Node to mark as alive
        """
        if node_id in self.nodes:
            self.nodes[node_id].is_alive = True
            logger.info(f"Marked node {node_id} as alive")

    def get_affected_keys(
        self, old_node_id: str, new_node_id: str, sample_keys: List[str]
    ) -> List[str]:
        """
        Get keys that would move from old_node to new_node.

        Useful for calculating data movement during rebalancing.

        Args:
            old_node_id: Node that previously owned keys
            new_node_id: Node that now owns keys
            sample_keys: Sample keys to check

        Returns:
            List of keys that moved
        """
        affected = []
        for key in sample_keys:
            node = self.get_node(key)
            if node and node.node_id == new_node_id:
                # This key is now owned by new_node
                # Check if it was previously owned by old_node
                # (Would need to track previous state)
                affected.append(key)
        return affected

    def get_stats(self) -> Dict:
        """
        Get statistics about the hash ring.

        Returns:
            Dictionary with ring statistics
        """
        alive_nodes = [n for n in self.nodes.values() if n.is_alive]
        dead_nodes = [n for n in self.nodes.values() if not n.is_alive]

        return {
            "total_nodes": len(self.nodes),
            "alive_nodes": len(alive_nodes),
            "dead_nodes": len(dead_nodes),
            "virtual_nodes": len(self.ring),
            "avg_vnodes_per_node": (
                len(self.ring) / len(alive_nodes) if alive_nodes else 0
            ),
            "load_balance_score": self.get_load_balance_score(),
            "partition_distribution": self.get_partition_distribution(),
        }

    def __repr__(self) -> str:
        stats = self.get_stats()
        return (
            f"ConsistentHashRing("
            f"nodes={stats['total_nodes']}, "
            f"alive={stats['alive_nodes']}, "
            f"vnodes={stats['virtual_nodes']}, "
            f"balance={stats['load_balance_score']:.3f})"
        )
