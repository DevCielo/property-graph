"""
Coordinator Node for Distributed Graph Queries.

The coordinator:
1. Receives queries from clients
2. Determines which partitions are needed
3. Routes sub-queries to worker nodes
4. Merges results
5. Monitors worker health
"""

import logging
import time
import uuid
from typing import Dict, List, Optional, Any, Set
from concurrent.futures import ThreadPoolExecutor, as_completed

from property_graph_engine.cluster.consistent_hash import ConsistentHashRing, Node
from property_graph_engine.cluster.partition_manager import PartitionManager
from property_graph_engine.cluster.rpc_protocol import (
    RPCClient,
    MessageType,
    QueryRequest,
    QueryResponse,
    HealthCheck,
)

logger = logging.getLogger(__name__)


class Coordinator:
    """
    Coordinator node for distributed query routing.

    Routes queries to appropriate worker nodes and merges results.
    """

    def __init__(
        self,
        hash_ring: ConsistentHashRing,
        partition_manager: PartitionManager,
        max_workers: int = 10,
    ):
        """
        Initialize coordinator.

        Args:
            hash_ring: Consistent hash ring for node assignment
            partition_manager: Partition manager
            max_workers: Max parallel workers for query execution
        """
        self.hash_ring = hash_ring
        self.partition_manager = partition_manager
        self.max_workers = max_workers

        # Thread pool for parallel queries
        self.executor = ThreadPoolExecutor(max_workers=max_workers)

        # Health monitoring
        self.health_check_interval = 10.0  # seconds
        self.last_health_check = 0.0

        # Statistics
        self.query_count = 0
        self.error_count = 0
        self.total_query_time = 0.0

    def execute_query(self, query: str, parameters: Optional[Dict] = None) -> Dict:
        """
        Execute a distributed query.

        Args:
            query: Query string
            parameters: Query parameters

        Returns:
            Query results with metadata
        """
        start_time = time.time()
        self.query_count += 1

        try:
            # Parse query to determine required partitions
            required_partitions = self._determine_partitions(query, parameters or {})

            logger.info(
                f"Executing query across {len(required_partitions)} partitions: "
                f"{required_partitions}"
            )

            # Route queries to workers
            results = self._execute_parallel_queries(
                query, parameters or {}, required_partitions
            )

            # Merge results
            merged_results = self._merge_results(results)

            execution_time = time.time() - start_time
            self.total_query_time += execution_time

            return {
                "results": merged_results,
                "execution_time": execution_time,
                "partitions_queried": len(required_partitions),
                "success": True,
            }

        except Exception as e:
            logger.error(f"Query execution failed: {e}")
            self.error_count += 1

            return {
                "results": None,
                "execution_time": time.time() - start_time,
                "success": False,
                "error": str(e),
            }

    def _determine_partitions(self, query: str, parameters: Dict) -> List[str]:
        """
        Determine which partitions are needed for a query.

        Args:
            query: Query string
            parameters: Query parameters

        Returns:
            List of partition IDs needed
        """
        # Simple heuristics for partition selection
        # Can be enhanced with query parsing

        # If partition specified explicitly
        if "partition_id" in parameters:
            return [parameters["partition_id"]]

        # If querying specific file/module
        if "file_path" in parameters:
            partition_id = self.partition_manager.get_partition_id(
                parameters["file_path"]
            )
            return [partition_id]

        # If querying by node type, check all partitions
        if query.startswith("get_nodes:") or "node_type" in parameters:
            return list(self.partition_manager.partitions.keys())

        # Default: query all partitions (scatter-gather)
        partitions = list(self.partition_manager.partitions.keys())

        if not partitions:
            logger.warning("No partitions available")

        return partitions

    def _execute_parallel_queries(
        self, query: str, parameters: Dict, partition_ids: List[str]
    ) -> Dict[str, Dict]:
        """
        Execute queries in parallel across partitions.

        Args:
            query: Query string
            parameters: Query parameters
            partition_ids: Partitions to query

        Returns:
            Dictionary mapping partition_id to results
        """
        results = {}
        futures = {}

        # Submit queries to thread pool
        for partition_id in partition_ids:
            future = self.executor.submit(
                self._execute_single_query, query, parameters, partition_id
            )
            futures[future] = partition_id

        # Collect results
        for future in as_completed(futures):
            partition_id = futures[future]
            try:
                result = future.result(timeout=30.0)
                results[partition_id] = result
            except Exception as e:
                logger.error(f"Query failed for partition {partition_id}: {e}")
                results[partition_id] = {
                    "success": False,
                    "error": str(e),
                    "results": [],
                }

        return results

    def _execute_single_query(
        self, query: str, parameters: Dict, partition_id: str
    ) -> Dict:
        """
        Execute a query on a single partition.

        Args:
            query: Query string
            parameters: Query parameters
            partition_id: Target partition

        Returns:
            Query results
        """
        # Record partition access
        self.partition_manager.record_access(partition_id)

        # Get nodes for this partition
        nodes = self.partition_manager.get_partition_nodes(partition_id)

        if not nodes:
            raise RuntimeError(f"No alive nodes for partition {partition_id}")

        # Try nodes in order (primary first, then replicas)
        last_error = None

        for node in nodes:
            try:
                # Connect to worker
                client = RPCClient(node.host, node.port, timeout=30.0)

                # Send query
                request_id = str(uuid.uuid4())
                query_req = QueryRequest(
                    query=query, partition_id=partition_id, parameters=parameters
                )

                response = client.send_request(
                    MessageType.QUERY_REQUEST, query_req.to_dict(), request_id
                )

                client.close()

                if not response:
                    raise RuntimeError("No response from worker")

                if response.message_type == MessageType.ERROR.value:
                    raise RuntimeError(response.payload.get("error", "Unknown error"))

                # Parse response
                query_resp = QueryResponse.from_dict(response.payload)

                if not query_resp.success:
                    raise RuntimeError(query_resp.error)

                return {
                    "success": True,
                    "results": query_resp.results,
                    "execution_time": query_resp.execution_time,
                    "partition_id": partition_id,
                    "node_id": node.node_id,
                }

            except Exception as e:
                logger.warning(f"Query failed on node {node.node_id}: {e}")
                last_error = e
                # Try next node (replica)
                continue

        # All nodes failed
        raise RuntimeError(
            f"Query failed on all nodes for partition {partition_id}: {last_error}"
        )

    def _merge_results(self, results: Dict[str, Dict]) -> List:
        """
        Merge results from multiple partitions.

        Args:
            results: Dictionary mapping partition_id to results

        Returns:
            Merged results list
        """
        merged = []

        for partition_id, result in results.items():
            if result.get("success") and result.get("results"):
                # Add partition info to each result
                partition_results = result["results"]

                if isinstance(partition_results, list):
                    # Add partition_id to each item if it's a dict
                    for item in partition_results:
                        if isinstance(item, dict):
                            item["_partition_id"] = partition_id
                    merged.extend(partition_results)
                else:
                    merged.append(partition_results)

        return merged

    def health_check(self, force: bool = False) -> Dict[str, Dict]:
        """
        Check health of all worker nodes.

        Args:
            force: Force health check even if recently checked

        Returns:
            Dictionary mapping node_id to health status
        """
        current_time = time.time()

        if not force and (current_time - self.last_health_check) < self.health_check_interval:
            logger.debug("Skipping health check (too soon)")
            return {}

        self.last_health_check = current_time

        logger.info("Running health check on all nodes")

        health_status = {}

        for node_id, node in self.hash_ring.nodes.items():
            try:
                # Connect to worker
                client = RPCClient(node.host, node.port, timeout=5.0)

                # Send health check
                request_id = str(uuid.uuid4())
                health_check = HealthCheck(timestamp=current_time)

                response = client.send_request(
                    MessageType.HEALTH_CHECK, health_check.to_dict(), request_id
                )

                client.close()

                if response and response.message_type == MessageType.HEALTH_RESPONSE.value:
                    health_status[node_id] = {
                        "is_healthy": True,
                        "details": response.payload,
                    }

                    # Update node status
                    self.hash_ring.mark_node_alive(node_id)
                else:
                    health_status[node_id] = {
                        "is_healthy": False,
                        "error": "No response",
                    }

                    # Mark node as dead
                    self.hash_ring.mark_node_dead(node_id)

            except Exception as e:
                logger.warning(f"Health check failed for node {node_id}: {e}")

                health_status[node_id] = {
                    "is_healthy": False,
                    "error": str(e),
                }

                # Mark node as dead
                self.hash_ring.mark_node_dead(node_id)

        return health_status

    def rebalance_partitions(self) -> Dict:
        """
        Rebalance partitions after node changes.

        Returns:
            Rebalancing statistics
        """
        logger.info("Rebalancing partitions")

        start_time = time.time()

        # Recompute partition assignments
        changes = self.partition_manager.rebalance()

        rebalance_time = time.time() - start_time

        logger.info(
            f"Rebalanced {len(changes)} partitions in {rebalance_time:.3f}s: {changes}"
        )

        return {
            "partitions_moved": len(changes),
            "changes": changes,
            "rebalance_time": rebalance_time,
        }

    def get_stats(self) -> Dict:
        """
        Get coordinator statistics.

        Returns:
            Statistics dictionary
        """
        avg_query_time = (
            self.total_query_time / self.query_count if self.query_count > 0 else 0.0
        )

        return {
            "query_count": self.query_count,
            "error_count": self.error_count,
            "avg_query_time": avg_query_time,
            "total_query_time": self.total_query_time,
            "partition_stats": self.partition_manager.get_stats(),
            "hash_ring_stats": self.hash_ring.get_stats(),
        }

    def shutdown(self) -> None:
        """Shutdown coordinator and cleanup resources."""
        logger.info("Shutting down coordinator")
        self.executor.shutdown(wait=True)

    def __repr__(self) -> str:
        return (
            f"Coordinator("
            f"nodes={len(self.hash_ring.nodes)}, "
            f"partitions={len(self.partition_manager.partitions)}, "
            f"queries={self.query_count})"
        )
