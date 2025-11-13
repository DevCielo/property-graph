"""
Tests for CPG Incremental Update Service

Tests orchestration, state management, and commit watching.
"""

import tempfile
import time
from pathlib import Path

import pytest

from property_graph_engine.service.state_manager import CommitRecord, CommitStatus, StateManager
from property_graph_engine.service.watcher import CommitWatcher


class TestStateManager:
    """Tests for StateManager."""

    @pytest.fixture
    def state_manager(self):
        """Create a temporary state manager."""
        with tempfile.TemporaryDirectory() as tmpdir:
            state_db = Path(tmpdir) / "state.db"
            manager = StateManager(str(state_db))
            yield manager
            manager.close()

    def test_record_commit(self, state_manager):
        """Test recording a commit."""
        record = CommitRecord(
            commit_sha="abc123",
            status=CommitStatus.COMPLETED,
            timestamp=time.time(),
            repository_path="/test/repo",
            files_changed=3,
            functions_affected=5,
            nodes_updated=10,
            edges_updated=15,
            processing_time=1.234,
        )

        state_manager.record_commit(record)

        # Retrieve and verify
        retrieved = state_manager.get_commit_record("abc123")
        assert retrieved is not None
        assert retrieved.commit_sha == "abc123"
        assert retrieved.status == CommitStatus.COMPLETED
        assert retrieved.files_changed == 3
        assert retrieved.functions_affected == 5

    def test_commit_status(self, state_manager):
        """Test checking commit status."""
        # Not processed
        assert state_manager.get_commit_status("xyz789") is None
        assert not state_manager.is_commit_processed("xyz789")

        # Record commit
        record = CommitRecord(
            commit_sha="xyz789",
            status=CommitStatus.COMPLETED,
            timestamp=time.time(),
            repository_path="/test/repo",
        )
        state_manager.record_commit(record)

        # Now processed
        assert state_manager.get_commit_status("xyz789") == CommitStatus.COMPLETED
        assert state_manager.is_commit_processed("xyz789")

    def test_failed_commits(self, state_manager):
        """Test retrieving failed commits."""
        # Record some commits
        for i in range(3):
            record = CommitRecord(
                commit_sha=f"commit{i}",
                status=CommitStatus.FAILED if i % 2 == 0 else CommitStatus.COMPLETED,
                timestamp=time.time(),
                repository_path="/test/repo",
                error_message="Test error" if i % 2 == 0 else None,
            )
            state_manager.record_commit(record)

        # Get failed commits
        failed = state_manager.get_failed_commits()
        assert len(failed) == 2
        assert all(r.status == CommitStatus.FAILED for r in failed)

    def test_audit_log(self, state_manager):
        """Test audit logging."""
        # Log some events
        state_manager.log_audit("test_event", "abc123", "Test message", {"key": "value"})
        state_manager.log_audit("another_event", None, "Another message")

        # Retrieve logs
        logs = state_manager.get_audit_log(limit=10)
        assert len(logs) >= 2

        # Check first log
        assert logs[0]["event_type"] in ["test_event", "another_event"]
        assert logs[0]["message"] in ["Test message", "Another message"]

    def test_statistics(self, state_manager):
        """Test statistics tracking."""
        # Record commits
        for i in range(5):
            record = CommitRecord(
                commit_sha=f"commit{i}",
                status=CommitStatus.COMPLETED if i < 3 else CommitStatus.FAILED,
                timestamp=time.time(),
                repository_path="/test/repo",
                nodes_updated=10,
                edges_updated=5,
                processing_time=1.0,
            )
            state_manager.record_commit(record)

        # Get statistics
        stats = state_manager.get_statistics()

        assert stats["commits_processed"] == 3
        assert stats["commits_failed"] == 2
        assert stats["avg_processing_time"] > 0
        assert stats["total_nodes_updated"] == 30  # 3 successful * 10 nodes

    def test_update_statistic(self, state_manager):
        """Test updating custom statistics."""
        state_manager.update_statistic("test_key", {"value": 123})

        # Verify stored (would need getter to fully test)
        # This mainly tests that it doesn't error


class TestCommitWatcher:
    """Tests for CommitWatcher."""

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

    def test_get_current_commit(self, git_repo):
        """Test getting current commit SHA."""
        watcher = CommitWatcher(str(git_repo))
        commit = watcher.get_current_commit()

        assert commit is not None
        assert len(commit) == 40  # Full SHA

    def test_get_new_commits(self, git_repo):
        """Test getting new commits."""
        import subprocess

        watcher = CommitWatcher(str(git_repo))
        first_commit = watcher.get_current_commit()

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
        new_commits = watcher.get_new_commits(first_commit)
        assert len(new_commits) == 1

    def test_get_commit_info(self, git_repo):
        """Test getting commit information."""
        watcher = CommitWatcher(str(git_repo))
        commit = watcher.get_current_commit()

        info = watcher.get_commit_info(commit)

        assert info["sha"] == commit
        assert info["message"] == "Initial commit"
        assert info["author"]
        assert info["timestamp"] > 0


class TestOrchestrator:
    """Tests for CPGOrchestrator."""

    def test_orchestrator_initialization(self):
        """Test creating an orchestrator."""
        import subprocess

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_path = Path(tmpdir) / "repo"
            repo_path.mkdir()

            # Initialize git repo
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
                ["git", "commit", "-m", "Initial"],
                cwd=repo_path,
                check=True,
                capture_output=True,
            )

            db_path = Path(tmpdir) / "graph.db"
            state_db_path = Path(tmpdir) / "state.db"

            from property_graph_engine.service.orchestrator import CPGOrchestrator

            orchestrator = CPGOrchestrator(
                repo_path=str(repo_path),
                db_path=str(db_path),
                state_db_path=str(state_db_path),
                poll_interval=1.0,
            )

            assert orchestrator.repo_path == repo_path
            assert not orchestrator._running

            # Get status
            status = orchestrator.get_status()
            assert "running" in status
            assert "queue_size" in status

            # Cleanup
            orchestrator.state_manager.close()
            orchestrator.db.close()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
