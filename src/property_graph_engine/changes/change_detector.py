"""
Main change detection system.

This module provides the ChangeDetector class that coordinates
Git integration, incremental parsing, and change analysis.
"""

import time
from pathlib import Path
from typing import Dict, List, Optional, Set

from property_graph_engine.changes.change_analyzer import ChangeAnalyzer
from property_graph_engine.changes.changeset import ChangeSet, FileChangeType
from property_graph_engine.changes.git_integration import GitRepository
from property_graph_engine.changes.incremental_parser import IncrementalParser


class ChangeDetector:
    """
    Main change detection system.

    Integrates Git repository monitoring, incremental parsing,
    and change impact analysis.

    Example:
        >>> detector = ChangeDetector("/path/to/repo")
        >>> changeset = detector.analyze_commit("abc123")
        >>> print(f"Modified: {len(changeset.affected_functions)} functions")
        >>> print(f"Impact: {len(changeset.impact_scope)} functions need re-analysis")
    """

    def __init__(
        self,
        repo_path: str,
        supported_extensions: Optional[Set[str]] = None,
    ):
        """
        Initialize change detector.

        Args:
            repo_path: Path to Git repository
            supported_extensions: File extensions to analyze (default: .py, .js, .ts)
        """
        self.repo_path = Path(repo_path)
        self.git = GitRepository(str(repo_path))
        self.parser = IncrementalParser()
        self.analyzer = ChangeAnalyzer()

        if supported_extensions is None:
            self.supported_extensions = {".py", ".js", ".ts", ".tsx", ".jsx"}
        else:
            self.supported_extensions = supported_extensions

    def analyze_commit(
        self,
        commit_sha: Optional[str] = None,
        enable_impact_analysis: bool = True,
    ) -> ChangeSet:
        """
        Analyze changes in a commit.

        Args:
            commit_sha: Commit SHA to analyze (default: HEAD)
            enable_impact_analysis: Whether to calculate impact scope

        Returns:
            ChangeSet with detected changes
        """
        start_time = time.time()

        if commit_sha is None:
            commit_sha = self.git.get_current_commit()

        # Get changed files
        file_changes = self.git.get_affected_files_by_extension(
            commit_sha, self.supported_extensions
        )

        # Create changeset
        changeset = ChangeSet(commit_sha=commit_sha, modified_files=file_changes)

        # Analyze each changed file
        for file_change in file_changes:
            # Skip deleted files for now (handle separately)
            if file_change.change_type == FileChangeType.DELETED:
                continue

            # Get old and new content
            old_content, new_content = self.git.get_file_content_at_commit(
                file_change.path, commit_sha
            )

            # Get language
            language = self._detect_language(file_change.path)

            # Parse with incremental parsing
            old_ast, new_ast, was_incremental = self.parser.update_file(
                file_change.path,
                new_content,
                old_content,
                language,
            )

            # Store ASTs
            if old_ast:
                changeset.old_asts[file_change.path] = old_ast
            if new_ast:
                changeset.new_asts[file_change.path] = new_ast

            # Get changed line ranges
            changed_lines = self.git.get_changed_lines(file_change.path, commit_sha)
            file_change.changed_lines = changed_lines

            # Analyze function changes
            func_changes = self.analyzer.analyze_function_changes(
                old_ast, new_ast, file_change.path, changed_lines
            )
            changeset.affected_functions.extend(func_changes)

            # Analyze class changes
            class_changes = self.analyzer.analyze_class_changes(
                old_ast, new_ast, file_change.path
            )
            changeset.affected_classes.extend(class_changes)

        # Calculate impact scope
        if enable_impact_analysis:
            changeset.impact_scope = self.analyzer.calculate_impact_scope(
                changeset.affected_functions
            )
        else:
            # Just include directly affected functions
            changeset.impact_scope = {
                f.function_id for f in changeset.affected_functions
            }

        # Collect statistics
        elapsed = time.time() - start_time
        changeset.statistics = {
            "elapsed_time": elapsed,
            "files_analyzed": len(file_changes),
            "incremental_parses": sum(
                1 for fc in file_changes if fc.path in changeset.new_asts
            ),
            "commit_sha": commit_sha,
            "commit_message": self.git.get_commit_message(commit_sha),
            "commit_author": self.git.get_commit_author(commit_sha),
            "commit_date": self.git.get_commit_date(commit_sha),
        }

        return changeset

    def analyze_uncommitted_changes(self) -> ChangeSet:
        """
        Analyze uncommitted changes in working directory.

        Returns:
            ChangeSet with detected changes
        """
        start_time = time.time()

        # Get changed files (compared to HEAD)
        file_changes = self.git.get_affected_files_by_extension(
            None, self.supported_extensions
        )

        changeset = ChangeSet(commit_sha=None, modified_files=file_changes)

        # Analyze each changed file
        for file_change in file_changes:
            if file_change.change_type == FileChangeType.DELETED:
                continue

            # Get old content from HEAD
            old_content = self.git.get_file_content(file_change.path, "HEAD")

            # Get new content from working directory
            new_content = self.git.get_file_content(file_change.path, None)

            # Get language
            language = self._detect_language(file_change.path)

            # Parse with incremental parsing
            old_ast, new_ast, was_incremental = self.parser.update_file(
                file_change.path,
                new_content,
                old_content,
                language,
            )

            # Store ASTs
            if old_ast:
                changeset.old_asts[file_change.path] = old_ast
            if new_ast:
                changeset.new_asts[file_change.path] = new_ast

            # Analyze changes
            func_changes = self.analyzer.analyze_function_changes(
                old_ast, new_ast, file_change.path, None
            )
            changeset.affected_functions.extend(func_changes)

            class_changes = self.analyzer.analyze_class_changes(
                old_ast, new_ast, file_change.path
            )
            changeset.affected_classes.extend(class_changes)

        # Calculate impact scope
        changeset.impact_scope = self.analyzer.calculate_impact_scope(
            changeset.affected_functions
        )

        # Statistics
        elapsed = time.time() - start_time
        changeset.statistics = {
            "elapsed_time": elapsed,
            "files_analyzed": len(file_changes),
            "uncommitted": True,
        }

        return changeset

    def analyze_file_change(
        self,
        file_path: str,
        old_content: str,
        new_content: str,
        language: Optional[str] = None,
    ) -> ChangeSet:
        """
        Analyze changes to a single file.

        Args:
            file_path: Path to the file
            old_content: Old file content
            new_content: New file content
            language: Programming language (auto-detected if None)

        Returns:
            ChangeSet with detected changes
        """
        start_time = time.time()

        if language is None:
            language = self._detect_language(file_path)

        # Parse with incremental parsing
        old_ast, new_ast, was_incremental = self.parser.update_file(
            file_path,
            new_content,
            old_content,
            language,
        )

        # Create changeset
        changeset = ChangeSet()
        changeset.old_asts[file_path] = old_ast
        changeset.new_asts[file_path] = new_ast

        # Analyze changes
        func_changes = self.analyzer.analyze_function_changes(
            old_ast, new_ast, file_path, None
        )
        changeset.affected_functions = func_changes

        class_changes = self.analyzer.analyze_class_changes(old_ast, new_ast, file_path)
        changeset.affected_classes = class_changes

        # Impact scope
        changeset.impact_scope = {f.function_id for f in func_changes}

        # Statistics
        elapsed = time.time() - start_time
        changeset.statistics = {
            "elapsed_time": elapsed,
            "was_incremental": was_incremental,
        }

        return changeset

    def get_cache_statistics(self) -> Dict[str, int]:
        """Get parser cache statistics."""
        return self.parser.get_cache_statistics()

    def clear_cache(self):
        """Clear parser cache."""
        self.parser.clear_cache()

    def _detect_language(self, file_path: str) -> Optional[str]:
        """Detect programming language from file extension."""
        ext = Path(file_path).suffix.lower()

        language_map = {
            ".py": "python",
            ".js": "javascript",
            ".jsx": "javascript",
            ".ts": "typescript",
            ".tsx": "typescript",
        }

        return language_map.get(ext)

    def __repr__(self) -> str:
        return f"ChangeDetector(repo='{self.repo_path}')"
