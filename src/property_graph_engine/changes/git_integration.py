"""
Git integration for change detection.

This module provides functionality for extracting diff information
from Git repositories.
"""

import re
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from property_graph_engine.changes.changeset import FileChange, FileChangeType


class GitRepository:
    """
    Git repository interface for change detection.

    Provides methods to extract diff information and analyze commits.
    """

    def __init__(self, repo_path: str):
        """
        Initialize Git repository.

        Args:
            repo_path: Path to the Git repository
        """
        self.repo_path = Path(repo_path)
        if not self.repo_path.exists():
            raise ValueError(f"Repository path does not exist: {repo_path}")

        # Verify it's a Git repository
        if not (self.repo_path / ".git").exists():
            raise ValueError(f"Not a Git repository: {repo_path}")

    def _run_git_command(self, *args: str) -> str:
        """
        Run a Git command and return output.

        Args:
            *args: Git command arguments

        Returns:
            Command output

        Raises:
            subprocess.CalledProcessError: If command fails
        """
        result = subprocess.run(
            ["git", "-C", str(self.repo_path)] + list(args),
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout

    def get_current_commit(self) -> str:
        """Get current HEAD commit SHA."""
        return self._run_git_command("rev-parse", "HEAD").strip()

    def get_changed_files(
        self, commit_sha: Optional[str] = None, compare_to: str = "HEAD~1"
    ) -> List[FileChange]:
        """
        Get list of changed files in a commit.

        Args:
            commit_sha: Commit to analyze (default: current HEAD)
            compare_to: What to compare against (default: previous commit)

        Returns:
            List of FileChange objects
        """
        if commit_sha:
            # Analyze specific commit
            diff_output = self._run_git_command("diff", "--name-status", f"{commit_sha}~1", commit_sha)
        else:
            # Analyze uncommitted changes (working directory vs HEAD)
            diff_output = self._run_git_command("diff", "--name-status", "HEAD")

        file_changes = []
        for line in diff_output.strip().split("\n"):
            if not line:
                continue

            parts = line.split("\t")
            if len(parts) < 2:
                continue

            status = parts[0]
            path = parts[1]

            # Parse change type
            if status.startswith("A"):
                change_type = FileChangeType.ADDED
            elif status.startswith("M"):
                change_type = FileChangeType.MODIFIED
            elif status.startswith("D"):
                change_type = FileChangeType.DELETED
            elif status.startswith("R"):
                change_type = FileChangeType.RENAMED
                # For renames, there are two paths
                if len(parts) >= 3:
                    old_path = path
                    path = parts[2]
                    file_changes.append(
                        FileChange(path=path, change_type=change_type, old_path=old_path)
                    )
                    continue
            elif status.startswith("C"):
                change_type = FileChangeType.COPIED
            else:
                # Unknown status, skip
                continue

            file_changes.append(FileChange(path=path, change_type=change_type))

        return file_changes

    def get_file_diff(self, file_path: str, commit_sha: Optional[str] = None) -> str:
        """
        Get diff for a specific file.

        Args:
            file_path: Path to the file
            commit_sha: Commit to analyze (default: current changes)

        Returns:
            Diff output
        """
        if commit_sha:
            return self._run_git_command("diff", f"{commit_sha}~1", commit_sha, "--", file_path)
        else:
            return self._run_git_command("diff", "HEAD~1", "HEAD", "--", file_path)

    def get_changed_lines(
        self, file_path: str, commit_sha: Optional[str] = None
    ) -> List[Tuple[int, int]]:
        """
        Get list of changed line ranges in a file.

        Args:
            file_path: Path to the file
            commit_sha: Commit to analyze

        Returns:
            List of (start_line, end_line) tuples
        """
        diff_output = self.get_file_diff(file_path, commit_sha)
        changed_ranges = []

        # Parse diff hunks to extract line numbers
        # Format: @@ -old_start,old_count +new_start,new_count @@
        hunk_pattern = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

        for line in diff_output.split("\n"):
            match = hunk_pattern.match(line)
            if match:
                new_start = int(match.group(3))
                new_count = int(match.group(4)) if match.group(4) else 1
                new_end = new_start + new_count - 1
                changed_ranges.append((new_start, new_end))

        return changed_ranges

    def get_file_content(self, file_path: str, commit_sha: Optional[str] = None) -> str:
        """
        Get file content at a specific commit.

        Args:
            file_path: Path to the file
            commit_sha: Commit SHA (default: working directory)

        Returns:
            File content
        """
        if commit_sha:
            return self._run_git_command("show", f"{commit_sha}:{file_path}")
        else:
            # Read from working directory
            full_path = self.repo_path / file_path
            if full_path.exists():
                return full_path.read_text()
            return ""

    def get_file_content_at_commit(self, file_path: str, commit_sha: str) -> Tuple[str, str]:
        """
        Get file content before and after a commit.

        Args:
            file_path: Path to the file
            commit_sha: Commit SHA

        Returns:
            Tuple of (old_content, new_content)
        """
        try:
            old_content = self._run_git_command("show", f"{commit_sha}~1:{file_path}")
        except subprocess.CalledProcessError:
            # File didn't exist before (new file)
            old_content = ""

        try:
            new_content = self._run_git_command("show", f"{commit_sha}:{file_path}")
        except subprocess.CalledProcessError:
            # File was deleted
            new_content = ""

        return old_content, new_content

    def get_commit_message(self, commit_sha: str) -> str:
        """Get commit message."""
        return self._run_git_command("log", "-1", "--pretty=%B", commit_sha).strip()

    def get_commit_author(self, commit_sha: str) -> str:
        """Get commit author."""
        return self._run_git_command("log", "-1", "--pretty=%an <%ae>", commit_sha).strip()

    def get_commit_date(self, commit_sha: str) -> str:
        """Get commit date."""
        return self._run_git_command("log", "-1", "--pretty=%ai", commit_sha).strip()

    def get_affected_files_by_extension(
        self, commit_sha: Optional[str] = None, extensions: Optional[Set[str]] = None
    ) -> List[FileChange]:
        """
        Get changed files filtered by extension.

        Args:
            commit_sha: Commit to analyze
            extensions: Set of extensions to filter (e.g., {'.py', '.js'})

        Returns:
            Filtered list of FileChange objects
        """
        all_changes = self.get_changed_files(commit_sha)

        if extensions is None:
            return all_changes

        return [
            fc
            for fc in all_changes
            if any(fc.path.endswith(ext) for ext in extensions)
        ]

    def is_file_tracked(self, file_path: str) -> bool:
        """Check if a file is tracked by Git."""
        try:
            self._run_git_command("ls-files", "--error-unmatch", file_path)
            return True
        except subprocess.CalledProcessError:
            return False
