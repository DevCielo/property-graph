"""
Commit Watcher

Monitors Git repository for new commits using polling.
"""

import subprocess
import time
from pathlib import Path
from typing import Callable, List, Optional


class CommitWatcher:
    """
    Watches a Git repository for new commits.

    Uses polling to check for new commits. Can be extended to use
    Git hooks for real-time detection.
    """

    def __init__(
        self,
        repo_path: str,
        poll_interval: float = 5.0,
        branch: str = "HEAD",
    ):
        """
        Initialize commit watcher.

        Args:
            repo_path: Path to Git repository
            poll_interval: Seconds between polls
            branch: Branch to monitor
        """
        self.repo_path = Path(repo_path)
        self.poll_interval = poll_interval
        self.branch = branch
        self.last_commit: Optional[str] = None
        self._running = False

    def get_current_commit(self) -> Optional[str]:
        """
        Get current HEAD commit SHA.

        Returns:
            Commit SHA or None if error
        """
        try:
            result = subprocess.run(
                ["git", "-C", str(self.repo_path), "rev-parse", self.branch],
                capture_output=True,
                text=True,
                check=True,
            )
            return result.stdout.strip()
        except subprocess.CalledProcessError:
            return None

    def get_new_commits(self, since_commit: Optional[str] = None) -> List[str]:
        """
        Get list of new commits since the given commit.

        Args:
            since_commit: Starting commit SHA (exclusive)

        Returns:
            List of commit SHAs in chronological order (oldest first)
        """
        try:
            if since_commit:
                # Get commits between since_commit and HEAD
                result = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(self.repo_path),
                        "rev-list",
                        "--reverse",
                        f"{since_commit}..{self.branch}",
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                )
            else:
                # Get all commits
                result = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(self.repo_path),
                        "rev-list",
                        "--reverse",
                        self.branch,
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                )

            commits = result.stdout.strip().split("\n")
            return [c for c in commits if c]  # Filter empty strings

        except subprocess.CalledProcessError:
            return []

    def watch(self, callback: Callable[[str], None], stop_event: Optional[Callable[[], bool]] = None):
        """
        Watch repository and call callback on new commits.

        Args:
            callback: Function to call with commit SHA
            stop_event: Optional function returning True to stop watching
        """
        self._running = True
        self.last_commit = self.get_current_commit()

        print(f"Watching repository: {self.repo_path}")
        print(f"Current commit: {self.last_commit}")
        print(f"Poll interval: {self.poll_interval}s")

        while self._running:
            # Check for stop event
            if stop_event and stop_event():
                break

            # Get new commits
            new_commits = self.get_new_commits(self.last_commit)

            # Process each new commit
            for commit_sha in new_commits:
                print(f"New commit detected: {commit_sha[:8]}")
                callback(commit_sha)
                self.last_commit = commit_sha

            # Wait before next poll
            time.sleep(self.poll_interval)

    def stop(self):
        """Stop watching."""
        self._running = False

    def get_commit_info(self, commit_sha: str) -> dict:
        """
        Get information about a commit.

        Args:
            commit_sha: Commit SHA

        Returns:
            Dictionary with commit info
        """
        try:
            # Get commit message
            result = subprocess.run(
                ["git", "-C", str(self.repo_path), "log", "-1", "--format=%B", commit_sha],
                capture_output=True,
                text=True,
                check=True,
            )
            message = result.stdout.strip()

            # Get author
            result = subprocess.run(
                ["git", "-C", str(self.repo_path), "log", "-1", "--format=%an <%ae>", commit_sha],
                capture_output=True,
                text=True,
                check=True,
            )
            author = result.stdout.strip()

            # Get timestamp
            result = subprocess.run(
                ["git", "-C", str(self.repo_path), "log", "-1", "--format=%ct", commit_sha],
                capture_output=True,
                text=True,
                check=True,
            )
            timestamp = int(result.stdout.strip())

            # Get stats
            result = subprocess.run(
                [
                    "git",
                    "-C",
                    str(self.repo_path),
                    "show",
                    "--stat",
                    "--format=",
                    commit_sha,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            stats = result.stdout.strip()

            return {
                "sha": commit_sha,
                "message": message,
                "author": author,
                "timestamp": timestamp,
                "stats": stats,
            }

        except subprocess.CalledProcessError:
            return {
                "sha": commit_sha,
                "message": "Unknown",
                "author": "Unknown",
                "timestamp": 0,
                "stats": "",
            }
