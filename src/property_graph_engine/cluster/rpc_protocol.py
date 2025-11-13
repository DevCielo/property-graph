"""
RPC Protocol for Inter-Node Communication.

Implements a simple JSON-based RPC protocol over TCP for
communication between coordinator and worker nodes.

Simpler than gRPC but sufficient for distributed graph operations.
"""

import json
import socket
import struct
import logging
from typing import Any, Dict, Optional
from dataclasses import dataclass, asdict, field
from enum import Enum

logger = logging.getLogger(__name__)


class MessageType(Enum):
    """RPC message types."""

    # Query operations
    QUERY_REQUEST = "query_request"
    QUERY_RESPONSE = "query_response"

    # Update operations
    UPDATE_REQUEST = "update_request"
    UPDATE_RESPONSE = "update_response"

    # Partition operations
    GET_PARTITION_REQUEST = "get_partition_request"
    GET_PARTITION_RESPONSE = "get_partition_response"

    # Health checks
    HEALTH_CHECK = "health_check"
    HEALTH_RESPONSE = "health_response"

    # Metadata
    METADATA_REQUEST = "metadata_request"
    METADATA_RESPONSE = "metadata_response"

    # Errors
    ERROR = "error"


@dataclass
class RPCMessage:
    """Base RPC message."""

    message_type: str
    request_id: str
    payload: Dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        """Serialize to JSON."""
        return json.dumps(
            {
                "message_type": self.message_type,
                "request_id": self.request_id,
                "payload": self.payload,
            }
        )

    @classmethod
    def from_json(cls, json_str: str) -> "RPCMessage":
        """Deserialize from JSON."""
        data = json.loads(json_str)
        return cls(
            message_type=data["message_type"],
            request_id=data["request_id"],
            payload=data.get("payload", {}),
        )


@dataclass
class QueryRequest:
    """Graph query request."""

    query: str
    partition_id: Optional[str] = None
    parameters: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "query": self.query,
            "partition_id": self.partition_id,
            "parameters": self.parameters,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "QueryRequest":
        return cls(**data)


@dataclass
class QueryResponse:
    """Graph query response."""

    results: Any
    partition_id: Optional[str] = None
    execution_time: float = 0.0
    success: bool = True
    error: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "results": self.results,
            "partition_id": self.partition_id,
            "execution_time": self.execution_time,
            "success": self.success,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "QueryResponse":
        return cls(**data)


@dataclass
class UpdateRequest:
    """Graph update request."""

    operation: str  # "add_node", "delete_node", "add_edge", etc.
    partition_id: str
    data: Dict[str, Any]

    def to_dict(self) -> Dict:
        return {
            "operation": self.operation,
            "partition_id": self.partition_id,
            "data": self.data,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "UpdateRequest":
        return cls(**data)


@dataclass
class UpdateResponse:
    """Graph update response."""

    success: bool
    nodes_affected: int = 0
    edges_affected: int = 0
    error: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "success": self.success,
            "nodes_affected": self.nodes_affected,
            "edges_affected": self.edges_affected,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "UpdateResponse":
        return cls(**data)


@dataclass
class HealthCheck:
    """Health check request."""

    timestamp: float

    def to_dict(self) -> Dict:
        return {"timestamp": self.timestamp}

    @classmethod
    def from_dict(cls, data: Dict) -> "HealthCheck":
        return cls(**data)


@dataclass
class HealthResponse:
    """Health check response."""

    is_healthy: bool
    partition_count: int
    node_count: int
    load: float  # CPU load
    timestamp: float

    def to_dict(self) -> Dict:
        return {
            "is_healthy": self.is_healthy,
            "partition_count": self.partition_count,
            "node_count": self.node_count,
            "load": self.load,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "HealthResponse":
        return cls(**data)


class RPCConnection:
    """
    RPC connection for sending/receiving messages.

    Protocol:
    1. Send 4-byte length prefix (network byte order)
    2. Send JSON message
    3. Receive 4-byte length prefix
    4. Receive JSON message
    """

    def __init__(self, sock: socket.socket):
        """
        Initialize RPC connection.

        Args:
            sock: Connected socket
        """
        self.sock = sock

    def send_message(self, message: RPCMessage) -> None:
        """
        Send an RPC message.

        Args:
            message: Message to send
        """
        # Serialize message
        data = message.to_json().encode("utf-8")

        # Send length prefix (4 bytes, network byte order)
        length = len(data)
        self.sock.sendall(struct.pack("!I", length))

        # Send message
        self.sock.sendall(data)

        logger.debug(f"Sent message: {message.message_type} ({length} bytes)")

    def receive_message(self, timeout: Optional[float] = 30.0) -> Optional[RPCMessage]:
        """
        Receive an RPC message.

        Args:
            timeout: Timeout in seconds

        Returns:
            Received message, or None on timeout
        """
        try:
            # Set timeout
            if timeout:
                self.sock.settimeout(timeout)

            # Receive length prefix
            length_data = self._recv_exactly(4)
            if not length_data:
                return None

            length = struct.unpack("!I", length_data)[0]

            # Receive message
            data = self._recv_exactly(length)
            if not data:
                return None

            # Deserialize
            message = RPCMessage.from_json(data.decode("utf-8"))

            logger.debug(f"Received message: {message.message_type} ({length} bytes)")

            return message

        except socket.timeout:
            logger.warning("RPC receive timeout")
            return None
        except Exception as e:
            logger.error(f"RPC receive error: {e}")
            return None

    def _recv_exactly(self, n: int) -> Optional[bytes]:
        """
        Receive exactly n bytes.

        Args:
            n: Number of bytes to receive

        Returns:
            Received bytes, or None on error
        """
        data = b""
        while len(data) < n:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                return None
            data += chunk
        return data

    def close(self) -> None:
        """Close the connection."""
        try:
            self.sock.close()
        except Exception as e:
            logger.error(f"Error closing connection: {e}")


class RPCClient:
    """RPC client for making requests to remote nodes."""

    def __init__(self, host: str, port: int, timeout: float = 30.0):
        """
        Initialize RPC client.

        Args:
            host: Remote host
            port: Remote port
            timeout: Connection timeout
        """
        self.host = host
        self.port = port
        self.timeout = timeout
        self.connection: Optional[RPCConnection] = None

    def connect(self) -> bool:
        """
        Connect to remote node.

        Returns:
            True if connected successfully
        """
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(self.timeout)
            sock.connect((self.host, self.port))

            self.connection = RPCConnection(sock)

            logger.info(f"Connected to {self.host}:{self.port}")
            return True

        except Exception as e:
            logger.error(f"Failed to connect to {self.host}:{self.port}: {e}")
            return False

    def send_request(
        self, message_type: MessageType, payload: Dict, request_id: str
    ) -> Optional[RPCMessage]:
        """
        Send request and wait for response.

        Args:
            message_type: Type of request
            payload: Request payload
            request_id: Unique request ID

        Returns:
            Response message, or None on error
        """
        if not self.connection:
            if not self.connect():
                return None

        try:
            # Send request
            request = RPCMessage(
                message_type=message_type.value, request_id=request_id, payload=payload
            )
            self.connection.send_message(request)

            # Receive response
            response = self.connection.receive_message(timeout=self.timeout)
            return response

        except Exception as e:
            logger.error(f"RPC request failed: {e}")
            self.close()
            return None

    def close(self) -> None:
        """Close connection."""
        if self.connection:
            self.connection.close()
            self.connection = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
