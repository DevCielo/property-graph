"""
Kafka Event Schemas

Defines the structure of events flowing through the streaming pipeline.
"""

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class CommitEvent:
    """
    Event emitted when a new Git commit is detected.

    Published to: code-commits topic
    """

    commit_sha: str
    repository_path: str
    timestamp: float
    author: str
    message: str
    changed_files: List[str] = field(default_factory=list)
    branch: str = "main"
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        """Serialize to JSON."""
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, json_str: str) -> "CommitEvent":
        """Deserialize from JSON."""
        data = json.loads(json_str)
        return cls(**data)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


@dataclass
class AnalysisTask:
    """
    Task for analyzing a specific function affected by a commit.

    Published to: analysis-tasks topic
    """

    task_id: str  # Unique task ID
    commit_sha: str
    repository_path: str
    file_path: str
    function_name: str
    function_id: str
    change_type: str  # 'added', 'modified', 'deleted'
    old_signature: Optional[str] = None
    new_signature: Optional[str] = None
    signature_changed: bool = False
    timestamp: float = 0.0
    retry_count: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        """Serialize to JSON."""
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, json_str: str) -> "AnalysisTask":
        """Deserialize from JSON."""
        data = json.loads(json_str)
        return cls(**data)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


@dataclass
class GraphUpdateEvent:
    """
    Event emitted when graph updates are applied.

    Published to: graph-updates topic
    """

    update_id: str  # Unique update ID
    commit_sha: str
    repository_path: str
    nodes_added: int = 0
    nodes_deleted: int = 0
    nodes_updated: int = 0
    edges_added: int = 0
    edges_deleted: int = 0
    edges_updated: int = 0
    functions_affected: int = 0
    processing_time: float = 0.0
    success: bool = True
    error_message: Optional[str] = None
    timestamp: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        """Serialize to JSON."""
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, json_str: str) -> "GraphUpdateEvent":
        """Deserialize from JSON."""
        data = json.loads(json_str)
        return cls(**data)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


@dataclass
class QueryRequest:
    """
    Event for API query requests (optional).

    Published to: query-requests topic
    """

    request_id: str
    query_type: str  # 'structural', 'semantic', 'pattern'
    query: str
    parameters: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = 0.0
    response_topic: Optional[str] = None

    def to_json(self) -> str:
        """Serialize to JSON."""
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, json_str: str) -> "QueryRequest":
        """Deserialize from JSON."""
        data = json.loads(json_str)
        return cls(**data)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)
