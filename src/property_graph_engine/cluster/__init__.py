"""
Distributed Graph Storage and Horizontal Scaling.

This module provides distributed CPG capabilities for handling
enterprise-scale codebases (10M+ LOC) across multiple machines.
"""

from property_graph_engine.cluster.consistent_hash import ConsistentHashRing, Node
from property_graph_engine.cluster.partition_manager import PartitionManager
from property_graph_engine.cluster.worker_node import WorkerNode
from property_graph_engine.cluster.coordinator import Coordinator
from property_graph_engine.cluster.cluster_manager import ClusterManager

__all__ = [
    "ConsistentHashRing",
    "Node",
    "PartitionManager",
    "WorkerNode",
    "Coordinator",
    "ClusterManager",
]
