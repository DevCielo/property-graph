"""
CPG Orchestrator

Coordinates the incremental update pipeline:
1. Detect changes (Mini-Project 3A)
2. Re-analyze affected functions
3. Apply graph updates (Mini-Project 3B)
"""

import queue
import threading
import time
from pathlib import Path
from typing import Dict, Optional

from property_graph_engine.changes import ChangeDetector
from property_graph_engine.cpg.cpg_generator import CPGGenerator
from property_graph_engine.service.state_manager import CommitRecord, CommitStatus, StateManager
from property_graph_engine.service.watcher import CommitWatcher
from property_graph_engine.storage.graph_db import GraphDB
from property_graph_engine.updates import GraphUpdater


class CPGOrchestrator:
    """
    Orchestrates the real-time incremental CPG update pipeline.

    Provides:
    - Commit monitoring
    - Change detection and analysis
    - Graph updates
    - Queue management
    - Failure handling
    - Performance optimization
    """

    def __init__(
        self,
        repo_path: str,
        db_path: str,
        state_db_path: str,
        poll_interval: float = 5.0,
        max_queue_size: int = 100,
        batch_size: int = 1,
        batch_timeout: float = 10.0,
    ):
        """
        Initialize orchestrator.

        Args:
            repo_path: Path to Git repository
            db_path: Path to graph database
            state_db_path: Path to state database
            poll_interval: Seconds between Git polls
            max_queue_size: Maximum commits in queue
            batch_size: Number of commits to batch together
            batch_timeout: Max seconds to wait for batch
        """
        self.repo_path = Path(repo_path)
        self.db_path = Path(db_path)

        # Initialize components
        self.watcher = CommitWatcher(repo_path, poll_interval=poll_interval)
        self.state_manager = StateManager(state_db_path)
        self.change_detector = ChangeDetector(repo_path)
        self.cpg_generator = CPGGenerator()
        self.db = GraphDB(str(db_path))
        self.updater = GraphUpdater(self.db, self.cpg_generator)

        # Queue for commits
        self.commit_queue: queue.Queue = queue.Queue(maxsize=max_queue_size)
        self.batch_size = batch_size
        self.batch_timeout = batch_timeout

        # Threading control
        self._running = False
        self._worker_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # Statistics
        self.stats = {
            "commits_processed": 0,
            "commits_failed": 0,
            "total_processing_time": 0.0,
        }

    def start(self):
        """Start the orchestration service."""
        if self._running:
            print("Service already running")
            return

        self._running = True

        # Log startup
        self.state_manager.log_audit(
            "service_start",
            None,
            f"CPG service started for repository: {self.repo_path}",
        )

        # Start worker thread
        self._worker_thread = threading.Thread(target=self._process_queue, daemon=True)
        self._worker_thread.start()

        print(f"🚀 CPG Service started")
        print(f"   Repository: {self.repo_path}")
        print(f"   Database: {self.db_path}")
        print(f"   Poll interval: {self.watcher.poll_interval}s")
        print()

        # Start watching
        try:
            self.watcher.watch(self._on_new_commit, stop_event=lambda: not self._running)
        except KeyboardInterrupt:
            print("\n⏹️  Stopping service...")
            self.stop()

    def stop(self):
        """Stop the orchestration service."""
        self._running = False
        self.watcher.stop()

        # Wait for worker thread to finish
        if self._worker_thread:
            self._worker_thread.join(timeout=30)

        # Close connections
        self.state_manager.close()
        self.db.close()

        # Log shutdown
        self.state_manager.log_audit(
            "service_stop",
            None,
            "CPG service stopped",
            self.stats,
        )

        print("✅ Service stopped")

    def _on_new_commit(self, commit_sha: str):
        """
        Handle new commit detection.

        Args:
            commit_sha: New commit SHA
        """
        # Check if already processed
        if self.state_manager.is_commit_processed(commit_sha):
            print(f"⏭️  Skipping already processed commit: {commit_sha[:8]}")
            return

        # Add to queue
        try:
            self.commit_queue.put(commit_sha, timeout=1.0)
            print(f"📥 Queued commit: {commit_sha[:8]} (queue size: {self.commit_queue.qsize()})")
        except queue.Full:
            print(f"⚠️  Queue full, skipping commit: {commit_sha[:8]}")
            self.state_manager.record_commit(
                CommitRecord(
                    commit_sha=commit_sha,
                    status=CommitStatus.SKIPPED,
                    timestamp=time.time(),
                    repository_path=str(self.repo_path),
                    error_message="Queue full",
                )
            )

    def _process_queue(self):
        """Process commits from queue (worker thread)."""
        while self._running:
            try:
                # Get commit from queue with timeout
                commit_sha = self.commit_queue.get(timeout=1.0)

                # Process the commit
                self._process_commit(commit_sha)

                # Mark as done
                self.commit_queue.task_done()

            except queue.Empty:
                # No commits in queue, continue
                continue
            except Exception as e:
                print(f"❌ Worker thread error: {e}")

    def _process_commit(self, commit_sha: str):
        """
        Process a single commit through the pipeline.

        Args:
            commit_sha: Commit SHA to process
        """
        start_time = time.time()

        # Record as processing
        record = CommitRecord(
            commit_sha=commit_sha,
            status=CommitStatus.PROCESSING,
            timestamp=start_time,
            repository_path=str(self.repo_path),
        )
        self.state_manager.record_commit(record)

        try:
            print(f"\n🔄 Processing commit: {commit_sha[:8]}")

            # Step 1: Detect changes
            print("   1️⃣  Detecting changes...")
            changeset = self.change_detector.analyze_commit(commit_sha)

            record.files_changed = len(changeset.modified_files)
            record.functions_affected = len(changeset.affected_functions)

            print(f"      Files changed: {record.files_changed}")
            print(f"      Functions affected: {record.functions_affected}")

            # Step 2: Re-analyze affected functions
            # (Simplified: would need actual re-parsing in production)
            print("   2️⃣  Re-analyzing functions...")
            new_analysis = {}
            # Note: In production, would parse new code and generate CPGs here

            # Step 3: Apply graph updates
            print("   3️⃣  Updating graph...")
            update_result = self.updater.apply_incremental_update(changeset, new_analysis)

            if update_result.success:
                record.nodes_updated = update_result.nodes_affected
                record.edges_updated = update_result.edges_affected
                record.processing_time = time.time() - start_time
                record.status = CommitStatus.COMPLETED

                print(f"      Nodes updated: {record.nodes_updated}")
                print(f"      Edges updated: {record.edges_updated}")
                print(f"      ⏱️  Completed in {record.processing_time:.3f}s")

                # Update stats
                self.stats["commits_processed"] += 1
                self.stats["total_processing_time"] += record.processing_time

            else:
                record.status = CommitStatus.FAILED
                record.error_message = update_result.error_message
                record.processing_time = time.time() - start_time

                print(f"      ❌ Update failed: {record.error_message}")

                # Update stats
                self.stats["commits_failed"] += 1

        except Exception as e:
            # Handle failure
            record.status = CommitStatus.FAILED
            record.error_message = str(e)
            record.processing_time = time.time() - start_time

            print(f"   ❌ Processing failed: {e}")

            # Update stats
            self.stats["commits_failed"] += 1

        finally:
            # Record final state
            self.state_manager.record_commit(record)

    def get_status(self) -> Dict:
        """
        Get current service status.

        Returns:
            Dictionary with service status
        """
        return {
            "running": self._running,
            "queue_size": self.commit_queue.qsize(),
            "last_commit": self.watcher.last_commit,
            "stats": self.stats,
            "db_stats": self.state_manager.get_statistics(),
        }

    def retry_failed_commits(self, max_retries: int = 10):
        """
        Retry failed commits.

        Args:
            max_retries: Maximum number of commits to retry
        """
        failed_commits = self.state_manager.get_failed_commits(limit=max_retries)

        print(f"Retrying {len(failed_commits)} failed commits...")

        for record in failed_commits:
            # Add back to queue
            try:
                self.commit_queue.put(record.commit_sha, timeout=1.0)
                print(f"   Queued: {record.commit_sha[:8]}")
            except queue.Full:
                print(f"   Queue full, skipping: {record.commit_sha[:8]}")
                break

    def get_audit_log(self, limit: int = 100) -> list:
        """
        Get recent audit log entries.

        Args:
            limit: Maximum number of entries

        Returns:
            List of audit log entries
        """
        return self.state_manager.get_audit_log(limit=limit)
