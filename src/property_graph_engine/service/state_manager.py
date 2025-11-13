"""
State Manager

Tracks processed commits, maintains audit log, and manages service state.
"""

import json
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional


class CommitStatus(str, Enum):
    """Status of a commit processing."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class CommitRecord:
    """Record of a processed commit."""

    commit_sha: str
    status: CommitStatus
    timestamp: float
    repository_path: str
    files_changed: int = 0
    functions_affected: int = 0
    nodes_updated: int = 0
    edges_updated: int = 0
    processing_time: float = 0.0
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class StateManager:
    """
    Manages service state including processed commits and audit log.

    Provides:
    - Commit tracking (which commits have been processed)
    - Audit logging (history of all operations)
    - Failure recovery (retry logic)
    - Statistics (performance metrics)
    """

    def __init__(self, state_db_path: str):
        """
        Initialize state manager.

        Args:
            state_db_path: Path to state database file
        """
        self.db_path = Path(state_db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._init_db()

    def _init_db(self):
        """Initialize state database schema."""
        cursor = self._conn.cursor()

        # Commits table
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS commits (
                commit_sha TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                timestamp REAL NOT NULL,
                repository_path TEXT NOT NULL,
                files_changed INTEGER DEFAULT 0,
                functions_affected INTEGER DEFAULT 0,
                nodes_updated INTEGER DEFAULT 0,
                edges_updated INTEGER DEFAULT 0,
                processing_time REAL DEFAULT 0.0,
                error_message TEXT,
                metadata TEXT
            )
        """
        )

        # Audit log table
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp REAL NOT NULL,
                event_type TEXT NOT NULL,
                commit_sha TEXT,
                message TEXT,
                details TEXT
            )
        """
        )

        # Statistics table
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS statistics (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at REAL NOT NULL
            )
        """
        )

        self._conn.commit()

    def record_commit(self, record: CommitRecord):
        """
        Record a commit processing result.

        Args:
            record: CommitRecord to store
        """
        cursor = self._conn.cursor()

        cursor.execute(
            """
            INSERT OR REPLACE INTO commits
            (commit_sha, status, timestamp, repository_path, files_changed,
             functions_affected, nodes_updated, edges_updated, processing_time,
             error_message, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                record.commit_sha,
                record.status.value,
                record.timestamp,
                record.repository_path,
                record.files_changed,
                record.functions_affected,
                record.nodes_updated,
                record.edges_updated,
                record.processing_time,
                record.error_message,
                json.dumps(record.metadata),
            ),
        )

        self._conn.commit()

        # Log to audit log
        self.log_audit(
            "commit_processed",
            record.commit_sha,
            f"Commit {record.status.value}: {record.commit_sha[:8]}",
            {
                "files_changed": record.files_changed,
                "processing_time": record.processing_time,
            },
        )

    def get_commit_status(self, commit_sha: str) -> Optional[CommitStatus]:
        """
        Get the status of a commit.

        Args:
            commit_sha: Commit SHA to check

        Returns:
            CommitStatus or None if not found
        """
        cursor = self._conn.cursor()
        cursor.execute("SELECT status FROM commits WHERE commit_sha = ?", (commit_sha,))
        row = cursor.fetchone()

        if row:
            return CommitStatus(row[0])
        return None

    def get_commit_record(self, commit_sha: str) -> Optional[CommitRecord]:
        """
        Get full commit record.

        Args:
            commit_sha: Commit SHA to retrieve

        Returns:
            CommitRecord or None if not found
        """
        cursor = self._conn.cursor()
        cursor.execute("SELECT * FROM commits WHERE commit_sha = ?", (commit_sha,))
        row = cursor.fetchone()

        if row:
            return CommitRecord(
                commit_sha=row[0],
                status=CommitStatus(row[1]),
                timestamp=row[2],
                repository_path=row[3],
                files_changed=row[4],
                functions_affected=row[5],
                nodes_updated=row[6],
                edges_updated=row[7],
                processing_time=row[8],
                error_message=row[9],
                metadata=json.loads(row[10]) if row[10] else {},
            )
        return None

    def is_commit_processed(self, commit_sha: str) -> bool:
        """
        Check if a commit has been successfully processed.

        Args:
            commit_sha: Commit SHA to check

        Returns:
            True if processed successfully
        """
        status = self.get_commit_status(commit_sha)
        return status == CommitStatus.COMPLETED

    def get_failed_commits(self, limit: int = 100) -> List[CommitRecord]:
        """
        Get failed commits for retry.

        Args:
            limit: Maximum number of records to return

        Returns:
            List of failed CommitRecords
        """
        cursor = self._conn.cursor()
        cursor.execute(
            """
            SELECT * FROM commits
            WHERE status = ?
            ORDER BY timestamp DESC
            LIMIT ?
        """,
            (CommitStatus.FAILED.value, limit),
        )

        records = []
        for row in cursor.fetchall():
            records.append(
                CommitRecord(
                    commit_sha=row[0],
                    status=CommitStatus(row[1]),
                    timestamp=row[2],
                    repository_path=row[3],
                    files_changed=row[4],
                    functions_affected=row[5],
                    nodes_updated=row[6],
                    edges_updated=row[7],
                    processing_time=row[8],
                    error_message=row[9],
                    metadata=json.loads(row[10]) if row[10] else {},
                )
            )

        return records

    def log_audit(
        self, event_type: str, commit_sha: Optional[str], message: str, details: Optional[Dict] = None
    ):
        """
        Log an audit event.

        Args:
            event_type: Type of event
            commit_sha: Related commit SHA
            message: Human-readable message
            details: Additional details dictionary
        """
        cursor = self._conn.cursor()

        cursor.execute(
            """
            INSERT INTO audit_log (timestamp, event_type, commit_sha, message, details)
            VALUES (?, ?, ?, ?, ?)
        """,
            (
                time.time(),
                event_type,
                commit_sha,
                message,
                json.dumps(details) if details else None,
            ),
        )

        self._conn.commit()

    def get_audit_log(self, limit: int = 100, event_type: Optional[str] = None) -> List[Dict]:
        """
        Get audit log entries.

        Args:
            limit: Maximum number of entries
            event_type: Filter by event type

        Returns:
            List of audit log entries
        """
        cursor = self._conn.cursor()

        if event_type:
            cursor.execute(
                """
                SELECT timestamp, event_type, commit_sha, message, details
                FROM audit_log
                WHERE event_type = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """,
                (event_type, limit),
            )
        else:
            cursor.execute(
                """
                SELECT timestamp, event_type, commit_sha, message, details
                FROM audit_log
                ORDER BY timestamp DESC
                LIMIT ?
            """,
                (limit,),
            )

        entries = []
        for row in cursor.fetchall():
            entries.append(
                {
                    "timestamp": row[0],
                    "event_type": row[1],
                    "commit_sha": row[2],
                    "message": row[3],
                    "details": json.loads(row[4]) if row[4] else None,
                }
            )

        return entries

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get service statistics.

        Returns:
            Dictionary of statistics
        """
        cursor = self._conn.cursor()

        # Count commits by status
        cursor.execute(
            """
            SELECT status, COUNT(*) as count
            FROM commits
            GROUP BY status
        """
        )
        status_counts = {row[0]: row[1] for row in cursor.fetchall()}

        # Average processing time
        cursor.execute(
            """
            SELECT AVG(processing_time), MAX(processing_time), MIN(processing_time)
            FROM commits
            WHERE status = ? AND processing_time > 0
        """,
            (CommitStatus.COMPLETED.value,),
        )
        row = cursor.fetchone()
        avg_time = row[0] if row[0] else 0
        max_time = row[1] if row[1] else 0
        min_time = row[2] if row[2] else 0

        # Total updates
        cursor.execute(
            """
            SELECT SUM(nodes_updated), SUM(edges_updated), SUM(functions_affected)
            FROM commits
            WHERE status = ?
        """,
            (CommitStatus.COMPLETED.value,),
        )
        row = cursor.fetchone()
        total_nodes = row[0] if row[0] else 0
        total_edges = row[1] if row[1] else 0
        total_functions = row[2] if row[2] else 0

        return {
            "commits_processed": status_counts.get(CommitStatus.COMPLETED.value, 0),
            "commits_failed": status_counts.get(CommitStatus.FAILED.value, 0),
            "commits_pending": status_counts.get(CommitStatus.PENDING.value, 0),
            "avg_processing_time": avg_time,
            "max_processing_time": max_time,
            "min_processing_time": min_time,
            "total_nodes_updated": total_nodes,
            "total_edges_updated": total_edges,
            "total_functions_affected": total_functions,
        }

    def update_statistic(self, key: str, value: Any):
        """
        Update a statistic value.

        Args:
            key: Statistic key
            value: Statistic value
        """
        cursor = self._conn.cursor()

        cursor.execute(
            """
            INSERT OR REPLACE INTO statistics (key, value, updated_at)
            VALUES (?, ?, ?)
        """,
            (key, json.dumps(value), time.time()),
        )

        self._conn.commit()

    def close(self):
        """Close database connection."""
        if self._conn:
            self._conn.close()
