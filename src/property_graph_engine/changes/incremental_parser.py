"""
Incremental parsing using Tree-sitter.

This module provides functionality for incrementally updating ASTs
when code changes, using Tree-sitter's incremental parsing API.
"""

import difflib
from typing import Any, Dict, List, Optional, Tuple

from property_graph_engine.changes.changeset import EditOperation
from property_graph_engine.parser.tree_sitter_parser import TreeSitterParser


class IncrementalParser:
    """
    Incremental parser using Tree-sitter.

    Maintains old ASTs and applies edits to update them efficiently.
    """

    def __init__(self):
        """Initialize incremental parser."""
        self.parser = TreeSitterParser()
        self._ast_cache: Dict[str, Any] = {}  # file_path -> AST
        self._content_cache: Dict[str, str] = {}  # file_path -> content

    def parse_file(
        self, file_path: str, content: str, language: Optional[str] = None
    ) -> Any:
        """
        Parse a file and cache the result.

        Args:
            file_path: Path to the file
            content: File content
            language: Programming language (auto-detected if None)

        Returns:
            Parsed AST
        """
        ast = self.parser.parse(content, file_path=file_path, language=language)

        # Cache AST and content
        self._ast_cache[file_path] = ast
        self._content_cache[file_path] = content

        return ast

    def update_file(
        self,
        file_path: str,
        new_content: str,
        old_content: Optional[str] = None,
        language: Optional[str] = None,
    ) -> Tuple[Any, Any, bool]:
        """
        Update a file with incremental parsing.

        Args:
            file_path: Path to the file
            new_content: New file content
            old_content: Old file content (from cache if None)
            language: Programming language

        Returns:
            Tuple of (old_ast, new_ast, was_incremental)
        """
        # Get old content and AST
        if old_content is None:
            old_content = self._content_cache.get(file_path, "")

        old_ast = self._ast_cache.get(file_path)

        # If no old AST, parse old content if provided
        if old_ast is None and old_content:
            # Parse the old content to get old AST
            old_ast = self.parser.parse(old_content, file_path=file_path, language=language)

        # Parse new content
        if old_ast is None:
            # No old AST available, just parse new content
            new_ast = self.parse_file(file_path, new_content, language)
            return None, new_ast, False

        # Check if we can use incremental parsing
        if not old_content or not hasattr(old_ast, "tree"):
            # No old content or not a Tree-sitter AST, do full parse
            new_ast = self.parse_file(file_path, new_content, language)
            return old_ast, new_ast, False

        # Try incremental parsing
        try:
            # Calculate edit operations
            edits = self._calculate_edits(old_content, new_content)

            if not edits:
                # No changes, return cached AST
                return old_ast, old_ast, True

            # Apply edits to tree
            tree = old_ast.tree
            for edit in edits:
                tree.edit(**edit.to_tree_sitter_edit())

            # Re-parse with the edited tree
            new_ast = self.parser.parse(
                new_content, file_path=file_path, language=language, old_tree=tree
            )

            # Update cache
            self._ast_cache[file_path] = new_ast
            self._content_cache[file_path] = new_content

            return old_ast, new_ast, True

        except Exception:
            # Incremental parsing failed, fall back to full parse
            new_ast = self.parse_file(file_path, new_content, language)
            return old_ast, new_ast, False

    def _calculate_edits(self, old_content: str, new_content: str) -> List[EditOperation]:
        """
        Calculate edit operations between old and new content.

        Args:
            old_content: Old file content
            new_content: New file content

        Returns:
            List of EditOperation objects
        """
        # Use difflib to find differences
        old_lines = old_content.splitlines(keepends=True)
        new_lines = new_content.splitlines(keepends=True)

        edits = []
        matcher = difflib.SequenceMatcher(None, old_lines, new_lines)

        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                continue

            # Calculate byte positions
            start_byte = sum(len(line.encode("utf-8")) for line in old_lines[:i1])
            old_end_byte = sum(len(line.encode("utf-8")) for line in old_lines[:i2])
            new_end_byte = start_byte + sum(
                len(line.encode("utf-8")) for line in new_lines[j1:j2]
            )

            # Calculate line/column positions
            start_point = (i1, 0)
            old_end_point = (i2, 0)
            new_end_point = (j1 + (j2 - j1), 0)

            edit = EditOperation(
                start_byte=start_byte,
                old_end_byte=old_end_byte,
                new_end_byte=new_end_byte,
                start_point=start_point,
                old_end_point=old_end_point,
                new_end_point=new_end_point,
            )
            edits.append(edit)

        return edits

    def get_cached_ast(self, file_path: str) -> Optional[Any]:
        """Get cached AST for a file."""
        return self._ast_cache.get(file_path)

    def get_cached_content(self, file_path: str) -> Optional[str]:
        """Get cached content for a file."""
        return self._content_cache.get(file_path)

    def clear_cache(self, file_path: Optional[str] = None):
        """
        Clear AST cache.

        Args:
            file_path: Specific file to clear (None for all)
        """
        if file_path:
            self._ast_cache.pop(file_path, None)
            self._content_cache.pop(file_path, None)
        else:
            self._ast_cache.clear()
            self._content_cache.clear()

    def get_cache_statistics(self) -> Dict[str, int]:
        """Get cache statistics."""
        return {
            "cached_asts": len(self._ast_cache),
            "cached_contents": len(self._content_cache),
        }
