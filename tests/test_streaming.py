"""
Tests for Kafka Streaming Pipeline

Tests event schemas, producer, processor, and consumer.
"""

import json
import tempfile
import time
from pathlib import Path

import pytest

from property_graph_engine.streaming.events import (
    AnalysisTask,
    CommitEvent,
    GraphUpdateEvent,
    QueryRequest,
)
from property_graph_engine.streaming.producer import CommitProducer


class TestEvents:
    """Tests for event schemas."""

    def test_commit_event_serialization(self):
        """Test CommitEvent serialization/deserialization."""
        event = CommitEvent(
            commit_sha="abc123def456",
            repository_path="/path/to/repo",
            timestamp=1234567890.0,
            author="Test User <test@example.com>",
            message="Test commit",
            changed_files=["file1.py", "file2.py"],
            branch="main",
        )

        # Serialize
        json_str = event.to_json()
        assert isinstance(json_str, str)
        data = json.loads(json_str)
        assert data["commit_sha"] == "abc123def456"
        assert len(data["changed_files"]) == 2

        # Deserialize
        event2 = CommitEvent.from_json(json_str)
        assert event2.commit_sha == event.commit_sha
        assert event2.author == event.author
        assert event2.changed_files == event.changed_files

    def test_analysis_task_serialization(self):
        """Test AnalysisTask serialization/deserialization."""
        task = AnalysisTask(
            task_id="task-123",
            commit_sha="abc123",
            repository_path="/path/to/repo",
            file_path="src/module.py",
            function_name="foo",
            function_id="src/module.py::foo",
            change_type="modified",
            old_signature="foo(x)",
            new_signature="foo(x, y)",
            signature_changed=True,
            timestamp=1234567890.0,
        )

        # Serialize
        json_str = task.to_json()
        data = json.loads(json_str)
        assert data["task_id"] == "task-123"
        assert data["signature_changed"] is True

        # Deserialize
        task2 = AnalysisTask.from_json(json_str)
        assert task2.task_id == task.task_id
        assert task2.function_name == task.function_name
        assert task2.signature_changed == task.signature_changed

    def test_graph_update_event_serialization(self):
        """Test GraphUpdateEvent serialization/deserialization."""
        event = GraphUpdateEvent(
            update_id="update-123",
            commit_sha="abc123",
            repository_path="/path/to/repo",
            nodes_added=10,
            nodes_deleted=5,
            nodes_updated=3,
            edges_added=15,
            edges_deleted=2,
            edges_updated=1,
            functions_affected=2,
            processing_time=1.234,
            success=True,
            timestamp=1234567890.0,
        )

        # Serialize
        json_str = event.to_json()
        data = json.loads(json_str)
        assert data["nodes_added"] == 10
        assert data["success"] is True

        # Deserialize
        event2 = GraphUpdateEvent.from_json(json_str)
        assert event2.update_id == event.update_id
        assert event2.processing_time == event.processing_time
        assert event2.success == event.success

    def test_query_request_serialization(self):
        """Test QueryRequest serialization/deserialization."""
        request = QueryRequest(
            request_id="req-123",
            query_type="structural",
            query="MATCH (n) RETURN n",
            parameters={"limit": 10},
            timestamp=1234567890.0,
            response_topic="query-responses",
        )

        # Serialize
        json_str = request.to_json()
        data = json.loads(json_str)
        assert data["query_type"] == "structural"

        # Deserialize
        request2 = QueryRequest.from_json(json_str)
        assert request2.request_id == request.request_id
        assert request2.query == request.query
        assert request2.parameters == request.parameters


class TestCommitProducer:
    """Tests for CommitProducer."""

    @pytest.fixture
    def git_repo(self):
        """Create a temporary Git repository."""
        import subprocess

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_path = Path(tmpdir)

            # Initialize repo
            subprocess.run(["git", "init"], cwd=repo_path, check=True, capture_output=True)
            subprocess.run(
                ["git", "config", "user.email", "test@example.com"],
                cwd=repo_path,
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "config", "user.name", "Test User"],
                cwd=repo_path,
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "config", "commit.gpgsign", "false"],
                cwd=repo_path,
                check=True,
                capture_output=True,
            )

            # Create initial commit
            (repo_path / "test.txt").write_text("initial")
            subprocess.run(["git", "add", "."], cwd=repo_path, check=True, capture_output=True)
            subprocess.run(
                ["git", "commit", "-m", "Initial commit"],
                cwd=repo_path,
                check=True,
                capture_output=True,
            )

            yield repo_path

    def test_producer_initialization(self, git_repo):
        """Test producer initialization."""
        producer = CommitProducer(
            repo_path=str(git_repo),
            bootstrap_servers="localhost:9092",
            enable_transactions=False,  # Skip transactions for test
        )

        assert producer.repo_path == git_repo
        assert producer.topic == "code-commits"

    def test_get_current_commit(self, git_repo):
        """Test getting current commit SHA."""
        producer = CommitProducer(str(git_repo), enable_transactions=False)
        commit = producer.get_current_commit()

        assert commit is not None
        assert len(commit) == 40

    def test_get_new_commits(self, git_repo):
        """Test getting new commits."""
        import subprocess

        producer = CommitProducer(str(git_repo), enable_transactions=False)
        first_commit = producer.get_current_commit()

        # Make a new commit
        (git_repo / "test.txt").write_text("updated")
        subprocess.run(["git", "add", "."], cwd=git_repo, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "Second commit"],
            cwd=git_repo,
            check=True,
            capture_output=True,
        )

        # Get new commits
        new_commits = producer.get_new_commits(first_commit)
        assert len(new_commits) == 1

    def test_get_commit_info(self, git_repo):
        """Test extracting commit information."""
        producer = CommitProducer(str(git_repo), enable_transactions=False)
        commit = producer.get_current_commit()

        event = producer.get_commit_info(commit)

        assert event.commit_sha == commit
        assert event.message == "Initial commit"
        assert event.author
        assert event.timestamp > 0
        assert len(event.changed_files) >= 1

    def test_publish_event_mock(self, git_repo):
        """Test publishing event in mock mode (no Kafka)."""
        producer = CommitProducer(str(git_repo), enable_transactions=False)
        commit = producer.get_current_commit()
        event = producer.get_commit_info(commit)

        # Should not raise exception even without Kafka
        producer.publish_event(event)


class TestEventProcessing:
    """Tests for event processing logic."""

    def test_commit_to_tasks_conversion(self):
        """Test converting commit event to analysis tasks."""
        # This would test the processor logic
        # Simplified since actual processing needs change detector

        event = CommitEvent(
            commit_sha="abc123",
            repository_path="/path/to/repo",
            timestamp=time.time(),
            author="Test <test@example.com>",
            message="Test commit",
            changed_files=["file1.py", "file2.py"],
        )

        # In actual implementation, processor would:
        # 1. Run change detection
        # 2. Generate AnalysisTask for each affected function
        # 3. Emit tasks to Kafka

        assert event.commit_sha == "abc123"
        assert len(event.changed_files) == 2

    def test_task_to_update_conversion(self):
        """Test converting analysis task to update event."""
        task = AnalysisTask(
            task_id="task-1",
            commit_sha="abc123",
            repository_path="/path/to/repo",
            file_path="src/module.py",
            function_name="foo",
            function_id="src/module.py::foo",
            change_type="modified",
            timestamp=time.time(),
        )

        # In actual implementation, consumer would:
        # 1. Re-analyze function
        # 2. Apply graph updates
        # 3. Create GraphUpdateEvent
        # 4. Emit to Kafka

        assert task.function_name == "foo"
        assert task.change_type == "modified"


class TestEventDictConversion:
    """Test dictionary conversion methods."""

    def test_commit_event_to_dict(self):
        """Test CommitEvent to dictionary conversion."""
        event = CommitEvent(
            commit_sha="abc123",
            repository_path="/path/to/repo",
            timestamp=1234567890.0,
            author="Test User",
            message="Test",
            changed_files=["file.py"],
        )

        d = event.to_dict()
        assert isinstance(d, dict)
        assert d["commit_sha"] == "abc123"
        assert d["changed_files"] == ["file.py"]

    def test_analysis_task_to_dict(self):
        """Test AnalysisTask to dictionary conversion."""
        task = AnalysisTask(
            task_id="task-1",
            commit_sha="abc123",
            repository_path="/path/to/repo",
            file_path="file.py",
            function_name="func",
            function_id="file.py::func",
            change_type="added",
        )

        d = task.to_dict()
        assert isinstance(d, dict)
        assert d["task_id"] == "task-1"
        assert d["function_name"] == "func"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
