"""
Worker Node for Distributed Graph Storage.

Each worker node:
1. Stores a subset of graph partitions
2. Handles queries for its partitions
3. Reports health to coordinator
4. Communicates via RPC
"""

import logging
import socket
import threading
import time
import uuid
from typing import Dict, List, Optional, Set
from pathlib import Path

from property_graph_engine.storage import GraphDB
from property_graph_engine.cluster.rpc_protocol import (
    RPCConnection,
    RPCMessage,
    MessageType,
    QueryRequest,
    QueryResponse,
    UpdateRequest,
    UpdateResponse,
    HealthCheck,
    HealthResponse,
)

logger = logging.getLogger(__name__)


class WorkerNode:
    """
    Worker node that stores and serves graph partitions.

    Each worker maintains:
    - Local graph database for assigned partitions
    - RPC server for handling requests
    - Health monitoring
    """

    def __init__(
        self,
        node_id: str,
        host: str = "localhost",
        port: int = 0,  # 0 = auto-assign
        storage_dir: Optional[str] = None,
    ):
        """
        Initialize worker node.

        Args:
            node_id: Unique node identifier
            host: Host to bind to
            port: Port to bind to (0 = auto-assign)
            storage_dir: Directory for partition storage
        """
        self.node_id = node_id
        self.host = host
        self.port = port

        # Storage
        if storage_dir:
            self.storage_dir = Path(storage_dir)
        else:
            self.storage_dir = Path(f"/tmp/cpg_worker_{node_id}")

        self.storage_dir.mkdir(parents=True, exist_ok=True)

        # Map partition_id -> GraphDB
        self.partitions: Dict[str, GraphDB] = {}

        # Server state
        self.server_socket: Optional[socket.socket] = None
        self.running = False
        self.server_thread: Optional[threading.Thread] = None

        # Statistics
        self.query_count = 0
        self.update_count = 0
        self.error_count = 0
        self.start_time = time.time()

    def start(self) -> bool:
        """
        Start the worker node server.

        Returns:
            True if started successfully
        """
        try:
            # Create server socket
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((self.host, self.port))

            # Get assigned port (if auto-assigned)
            self.port = self.server_socket.getsockname()[1]

            self.server_socket.listen(5)

            logger.info(f"Worker {self.node_id} listening on {self.host}:{self.port}")

            # Start server thread
            self.running = True
            self.server_thread = threading.Thread(target=self._server_loop, daemon=True)
            self.server_thread.start()

            return True

        except Exception as e:
            logger.error(f"Failed to start worker {self.node_id}: {e}")
            return False

    def stop(self) -> None:
        """Stop the worker node server."""
        logger.info(f"Stopping worker {self.node_id}")

        self.running = False

        # Close server socket
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass

        # Close all partition databases
        for partition_id, db in self.partitions.items():
            try:
                db.close()
            except Exception as e:
                logger.error(f"Error closing partition {partition_id}: {e}")

        # Wait for server thread
        if self.server_thread:
            self.server_thread.join(timeout=5.0)

        logger.info(f"Worker {self.node_id} stopped")

    def _server_loop(self) -> None:
        """Main server loop accepting connections."""
        while self.running:
            try:
                # Accept connection
                self.server_socket.settimeout(1.0)
                client_sock, client_addr = self.server_socket.accept()

                logger.debug(f"Accepted connection from {client_addr}")

                # Handle in separate thread
                client_thread = threading.Thread(
                    target=self._handle_client, args=(client_sock,), daemon=True
                )
                client_thread.start()

            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    logger.error(f"Server loop error: {e}")

    def _handle_client(self, client_sock: socket.socket) -> None:
        """
        Handle a client connection.

        Args:
            client_sock: Client socket
        """
        connection = RPCConnection(client_sock)

        try:
            # Receive request
            request = connection.receive_message(timeout=30.0)
            if not request:
                return

            # Route to handler
            if request.message_type == MessageType.QUERY_REQUEST.value:
                response = self._handle_query(request)
            elif request.message_type == MessageType.UPDATE_REQUEST.value:
                response = self._handle_update(request)
            elif request.message_type == MessageType.HEALTH_CHECK.value:
                response = self._handle_health_check(request)
            elif request.message_type == MessageType.METADATA_REQUEST.value:
                response = self._handle_metadata_request(request)
            else:
                response = self._create_error_response(
                    request, f"Unknown message type: {request.message_type}"
                )

            # Send response
            connection.send_message(response)

        except Exception as e:
            logger.error(f"Error handling client: {e}")
            self.error_count += 1
        finally:
            connection.close()

    def _handle_query(self, request: RPCMessage) -> RPCMessage:
        """
        Handle a query request.

        Args:
            request: Query request message

        Returns:
            Query response message
        """
        try:
            query_req = QueryRequest.from_dict(request.payload)

            if not query_req.partition_id:
                return self._create_error_response(
                    request, "partition_id required for query"
                )

            # Get partition database
            db = self._get_partition(query_req.partition_id)
            if not db:
                return self._create_error_response(
                    request, f"Partition {query_req.partition_id} not found"
                )

            # Execute query
            start_time = time.time()
            results = self._execute_query(db, query_req.query, query_req.parameters)
            execution_time = time.time() - start_time

            self.query_count += 1

            # Create response
            query_resp = QueryResponse(
                results=results,
                partition_id=query_req.partition_id,
                execution_time=execution_time,
                success=True,
            )

            return RPCMessage(
                message_type=MessageType.QUERY_RESPONSE.value,
                request_id=request.request_id,
                payload=query_resp.to_dict(),
            )

        except Exception as e:
            logger.error(f"Query error: {e}")
            self.error_count += 1
            return self._create_error_response(request, str(e))

    def _handle_update(self, request: RPCMessage) -> RPCMessage:
        """
        Handle an update request.

        Args:
            request: Update request message

        Returns:
            Update response message
        """
        try:
            update_req = UpdateRequest.from_dict(request.payload)

            # Get partition database
            db = self._get_partition(update_req.partition_id)
            if not db:
                # Create partition on-demand
                db = self._create_partition(update_req.partition_id)

            # Execute update
            result = self._execute_update(db, update_req.operation, update_req.data)

            self.update_count += 1

            # Create response
            update_resp = UpdateResponse(
                success=result["success"],
                nodes_affected=result.get("nodes_affected", 0),
                edges_affected=result.get("edges_affected", 0),
            )

            return RPCMessage(
                message_type=MessageType.UPDATE_RESPONSE.value,
                request_id=request.request_id,
                payload=update_resp.to_dict(),
            )

        except Exception as e:
            logger.error(f"Update error: {e}")
            self.error_count += 1
            return self._create_error_response(request, str(e))

    def _handle_health_check(self, request: RPCMessage) -> RPCMessage:
        """
        Handle a health check request.

        Args:
            request: Health check request

        Returns:
            Health check response
        """
        try:
            # Calculate load (simplified)
            uptime = time.time() - self.start_time
            load = self.query_count / uptime if uptime > 0 else 0.0

            # Count nodes across all partitions (simplified)
            total_nodes = 0
            for db in self.partitions.values():
                stats = db.get_statistics()
                total_nodes += stats.get("node_count", 0)

            health_resp = HealthResponse(
                is_healthy=True,
                partition_count=len(self.partitions),
                node_count=total_nodes,
                load=load,
                timestamp=time.time(),
            )

            return RPCMessage(
                message_type=MessageType.HEALTH_RESPONSE.value,
                request_id=request.request_id,
                payload=health_resp.to_dict(),
            )

        except Exception as e:
            logger.error(f"Health check error: {e}")
            return self._create_error_response(request, str(e))

    def _handle_metadata_request(self, request: RPCMessage) -> RPCMessage:
        """
        Handle a metadata request.

        Args:
            request: Metadata request

        Returns:
            Metadata response
        """
        try:
            metadata = {
                "node_id": self.node_id,
                "partitions": list(self.partitions.keys()),
                "partition_count": len(self.partitions),
                "query_count": self.query_count,
                "update_count": self.update_count,
                "error_count": self.error_count,
                "uptime": time.time() - self.start_time,
            }

            return RPCMessage(
                message_type=MessageType.METADATA_RESPONSE.value,
                request_id=request.request_id,
                payload=metadata,
            )

        except Exception as e:
            logger.error(f"Metadata request error: {e}")
            return self._create_error_response(request, str(e))

    def _get_partition(self, partition_id: str) -> Optional[GraphDB]:
        """
        Get partition database.

        Args:
            partition_id: Partition ID

        Returns:
            GraphDB instance, or None if not found
        """
        return self.partitions.get(partition_id)

    def _create_partition(self, partition_id: str) -> GraphDB:
        """
        Create a new partition database.

        Args:
            partition_id: Partition ID

        Returns:
            GraphDB instance
        """
        db_path = self.storage_dir / f"partition_{partition_id.replace('/', '_')}.db"
        db = GraphDB(str(db_path))

        self.partitions[partition_id] = db

        logger.info(f"Created partition {partition_id} at {db_path}")

        return db

    def _execute_query(self, db: GraphDB, query: str, parameters: Dict) -> List:
        """
        Execute a query on a partition.

        Args:
            db: Partition database
            query: Query string
            parameters: Query parameters

        Returns:
            Query results
        """
        # Simple query execution (can be enhanced with query parser)
        # For now, support basic operations

        if query.startswith("get_node:"):
            node_id = query.split(":", 1)[1]
            node = db.get_node(node_id)
            return [node] if node else []

        elif query.startswith("get_all_nodes"):
            # Use query_nodes to get all nodes
            result = db.query_nodes()
            return result

        else:
            raise ValueError(f"Unsupported query: {query}")

    def _execute_update(self, db: GraphDB, operation: str, data: Dict) -> Dict:
        """
        Execute an update operation.

        Args:
            db: Partition database
            operation: Operation type
            data: Operation data

        Returns:
            Result dictionary
        """
        # Updates not yet implemented for simplified version
        # In full implementation, would use db.insert_graph()
        return {"success": True, "nodes_affected": 0, "edges_affected": 0}

    def _create_error_response(
        self, request: RPCMessage, error_message: str
    ) -> RPCMessage:
        """
        Create an error response.

        Args:
            request: Original request
            error_message: Error message

        Returns:
            Error response message
        """
        return RPCMessage(
            message_type=MessageType.ERROR.value,
            request_id=request.request_id,
            payload={"error": error_message},
        )

    def load_partition(self, partition_id: str, cpg_data: Dict) -> bool:
        """
        Load a partition from CPG data.

        Args:
            partition_id: Partition ID
            cpg_data: CPG data (file list or CodePropertyGraph)

        Returns:
            True if loaded successfully
        """
        try:
            db = self._get_partition(partition_id)
            if not db:
                db = self._create_partition(partition_id)

            # For now, just track that partition exists
            # In full implementation, would insert CPG into database
            # using db.insert_graph(cpg)

            logger.info(
                f"Loaded partition {partition_id}: "
                f"{cpg_data.get('file_count', 0)} files"
            )

            return True

        except Exception as e:
            logger.error(f"Failed to load partition {partition_id}: {e}")
            return False

    def get_stats(self) -> Dict:
        """
        Get worker node statistics.

        Returns:
            Statistics dictionary
        """
        total_nodes = 0
        total_edges = 0
        for db in self.partitions.values():
            stats = db.get_statistics()
            total_nodes += stats.get("node_count", 0)
            total_edges += stats.get("edge_count", 0)

        return {
            "node_id": self.node_id,
            "host": self.host,
            "port": self.port,
            "partition_count": len(self.partitions),
            "total_nodes": total_nodes,
            "total_edges": total_edges,
            "query_count": self.query_count,
            "update_count": self.update_count,
            "error_count": self.error_count,
            "uptime": time.time() - self.start_time,
            "running": self.running,
        }

    def __repr__(self) -> str:
        return (
            f"WorkerNode("
            f"id={self.node_id}, "
            f"host={self.host}:{self.port}, "
            f"partitions={len(self.partitions)}, "
            f"running={self.running})"
        )

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()
