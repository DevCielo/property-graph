"""
Data structures for representing code changes.

This module defines the ChangeSet and related data structures used
to represent changes detected in a Git repository.
"""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


class ChangeType(Enum):
    """Type of change made to a code element."""

    ADDED = "added"
    MODIFIED = "modified"
    DELETED = "deleted"
    RENAMED = "renamed"


class FileChangeType(Enum):
    """Type of change made to a file."""

    ADDED = "A"
    MODIFIED = "M"
    DELETED = "D"
    RENAMED = "R"
    COPIED = "C"


@dataclass
class FileChange:
    """Represents a change to a file."""

    path: str
    change_type: FileChangeType
    old_path: Optional[str] = None  # For renames
    additions: int = 0
    deletions: int = 0
    changed_lines: List[Tuple[int, int]] = field(default_factory=list)  # (start, end) ranges


@dataclass
class FunctionChange:
    """Represents a change to a function."""

    function_id: str  # Unique identifier
    name: str
    file_path: str
    change_type: ChangeType
    old_signature: Optional[str] = None
    new_signature: Optional[str] = None
    signature_changed: bool = False
    start_line: Optional[int] = None
    end_line: Optional[int] = None


@dataclass
class ClassChange:
    """Represents a change to a class."""

    class_id: str
    name: str
    file_path: str
    change_type: ChangeType
    modified_methods: List[str] = field(default_factory=list)
    added_methods: List[str] = field(default_factory=list)
    deleted_methods: List[str] = field(default_factory=list)


@dataclass
class ChangeSet:
    """
    Represents a complete set of changes from a commit or diff.

    This is the main data structure returned by the ChangeDetector.

    Attributes:
        commit_sha: Git commit hash (if analyzing a commit)
        modified_files: List of files that were changed
        affected_functions: Functions that were modified
        affected_classes: Classes that were modified
        old_asts: Mapping of file paths to old ASTs
        new_asts: Mapping of file paths to new ASTs
        impact_scope: Set of function IDs that may be affected (transitive)
        statistics: Statistics about the changes
    """

    commit_sha: Optional[str] = None
    modified_files: List[FileChange] = field(default_factory=list)
    affected_functions: List[FunctionChange] = field(default_factory=list)
    affected_classes: List[ClassChange] = field(default_factory=list)
    old_asts: Dict[str, Any] = field(default_factory=dict)
    new_asts: Dict[str, Any] = field(default_factory=dict)
    impact_scope: Set[str] = field(default_factory=set)  # Function IDs
    dependent_files: Set[str] = field(default_factory=set)
    statistics: Dict[str, Any] = field(default_factory=dict)

    def get_modified_file_paths(self) -> List[str]:
        """Get list of modified file paths."""
        return [fc.path for fc in self.modified_files]

    def get_added_functions(self) -> List[FunctionChange]:
        """Get functions that were added."""
        return [f for f in self.affected_functions if f.change_type == ChangeType.ADDED]

    def get_modified_functions(self) -> List[FunctionChange]:
        """Get functions that were modified."""
        return [f for f in self.affected_functions if f.change_type == ChangeType.MODIFIED]

    def get_deleted_functions(self) -> List[FunctionChange]:
        """Get functions that were deleted."""
        return [f for f in self.affected_functions if f.change_type == ChangeType.DELETED]

    def has_signature_changes(self) -> bool:
        """Check if any function signatures changed."""
        return any(f.signature_changed for f in self.affected_functions)

    def get_impact_summary(self) -> Dict[str, int]:
        """Get summary of impact."""
        return {
            "modified_files": len(self.modified_files),
            "affected_functions": len(self.affected_functions),
            "affected_classes": len(self.affected_classes),
            "impact_scope": len(self.impact_scope),
            "dependent_files": len(self.dependent_files),
            "functions_added": len(self.get_added_functions()),
            "functions_modified": len(self.get_modified_functions()),
            "functions_deleted": len(self.get_deleted_functions()),
            "signature_changes": sum(1 for f in self.affected_functions if f.signature_changed),
        }

    def __repr__(self) -> str:
        summary = self.get_impact_summary()
        return (
            f"ChangeSet(commit={self.commit_sha or 'N/A'}, "
            f"files={summary['modified_files']}, "
            f"functions={summary['affected_functions']}, "
            f"impact={summary['impact_scope']})"
        )


@dataclass
class EditOperation:
    """Represents an edit operation for incremental parsing."""

    start_byte: int
    old_end_byte: int
    new_end_byte: int
    start_point: Tuple[int, int]  # (row, column)
    old_end_point: Tuple[int, int]
    new_end_point: Tuple[int, int]

    def to_tree_sitter_edit(self) -> Dict[str, Any]:
        """Convert to Tree-sitter edit format."""
        return {
            "start_byte": self.start_byte,
            "old_end_byte": self.old_end_byte,
            "new_end_byte": self.new_end_byte,
            "start_point": self.start_point,
            "old_end_point": self.old_end_point,
            "new_end_point": self.new_end_point,
        }
