"""
Language grammar loader for Tree-sitter parsers.

This module handles loading and caching of Tree-sitter language grammars.
"""

import os
from enum import Enum
from pathlib import Path
from typing import Dict, Optional

from tree_sitter import Language


class SupportedLanguage(str, Enum):
    """Supported programming languages."""

    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    TSX = "tsx"


class LanguageLoader:
    """
    Manages loading and caching of Tree-sitter language grammars.

    This class handles the initialization of Tree-sitter parsers for different
    programming languages, with lazy loading and caching for performance.
    """

    def __init__(self):
        """Initialize the language loader."""
        self._languages: Dict[SupportedLanguage, Language] = {}
        self._build_dir = Path.home() / ".cache" / "property_graph_engine" / "grammars"
        self._build_dir.mkdir(parents=True, exist_ok=True)

    def get_language(self, language: SupportedLanguage) -> Language:
        """
        Get a Tree-sitter Language object for the specified language.

        Args:
            language: The language to load.

        Returns:
            A Tree-sitter Language object.

        Raises:
            ValueError: If the language is not supported.
        """
        if language in self._languages:
            return self._languages[language]

        # Load the language
        ts_language = self._load_language(language)
        self._languages[language] = ts_language
        return ts_language

    def _load_language(self, language: SupportedLanguage) -> Language:
        """
        Load a Tree-sitter language grammar.

        Args:
            language: The language to load.

        Returns:
            A Tree-sitter Language object.

        Raises:
            ImportError: If the language module cannot be imported.
            ValueError: If the language is not supported.
        """
        try:
            if language == SupportedLanguage.PYTHON:
                import tree_sitter_python
                return Language(tree_sitter_python.language())

            elif language == SupportedLanguage.JAVASCRIPT:
                import tree_sitter_javascript
                return Language(tree_sitter_javascript.language())

            elif language == SupportedLanguage.TYPESCRIPT:
                import tree_sitter_typescript
                return Language(tree_sitter_typescript.language_typescript())

            elif language == SupportedLanguage.TSX:
                import tree_sitter_typescript
                return Language(tree_sitter_typescript.language_tsx())

            else:
                raise ValueError(f"Unsupported language: {language}")

        except ImportError as e:
            raise ImportError(
                f"Failed to import Tree-sitter grammar for {language}. "
                f"Make sure tree-sitter-{language} is installed. Error: {e}"
            )

    def is_supported(self, language_str: str) -> bool:
        """
        Check if a language is supported.

        Args:
            language_str: Language identifier string.

        Returns:
            True if the language is supported, False otherwise.
        """
        try:
            SupportedLanguage(language_str.lower())
            return True
        except ValueError:
            return False

    def from_file_extension(self, file_path: str) -> Optional[SupportedLanguage]:
        """
        Determine language from file extension.

        Args:
            file_path: Path to the source file.

        Returns:
            The detected language, or None if not recognized.
        """
        ext = Path(file_path).suffix.lower()

        extension_map = {
            ".py": SupportedLanguage.PYTHON,
            ".pyw": SupportedLanguage.PYTHON,
            ".js": SupportedLanguage.JAVASCRIPT,
            ".mjs": SupportedLanguage.JAVASCRIPT,
            ".cjs": SupportedLanguage.JAVASCRIPT,
            ".ts": SupportedLanguage.TYPESCRIPT,
            ".tsx": SupportedLanguage.TSX,
        }

        return extension_map.get(ext)

    def clear_cache(self) -> None:
        """Clear the cached languages, forcing a reload on next use."""
        self._languages.clear()


# Global singleton instance
_loader: Optional[LanguageLoader] = None


def get_language_loader() -> LanguageLoader:
    """
    Get the global language loader instance.

    Returns:
        The global LanguageLoader instance.
    """
    global _loader
    if _loader is None:
        _loader = LanguageLoader()
    return _loader
