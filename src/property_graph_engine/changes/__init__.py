"""
Change Detection System for Incremental Parsing.

This module provides functionality for detecting code changes in Git repositories
and performing incremental parsing using Tree-sitter.
"""

from property_graph_engine.changes.change_detector import ChangeDetector
from property_graph_engine.changes.changeset import ChangeSet

__all__ = ["ChangeDetector", "ChangeSet"]
