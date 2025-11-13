"""
Tree-sitter parser wrapper for multi-language source code parsing.

This module provides the main TreeSitterParser class that converts source code
into unified AST representations.
"""

import json
import time
from pathlib import Path
from typing import Dict, Optional, Union

from tree_sitter import Parser

from property_graph_engine.ast.ast_node import ASTNode
from property_graph_engine.parser.extractors import get_extractor
from property_graph_engine.parser.language_loader import (
    SupportedLanguage,
    get_language_loader,
)


class ParseError(Exception):
    """Exception raised when parsing fails."""

    pass


class TreeSitterParser:
    """
    Main parser class for converting source code to unified AST.

    This class provides a high-level interface for parsing source code
    from multiple programming languages into a unified AST representation.
    """

    def __init__(self):
        """Initialize the Tree-sitter parser."""
        self._language_loader = get_language_loader()
        self._parsers: Dict[SupportedLanguage, Parser] = {}

    def parse(
        self,
        code: Union[str, bytes],
        language: Optional[Union[str, SupportedLanguage]] = None,
        file_path: Optional[str] = None,
    ) -> ASTNode:
        """
        Parse source code into a unified AST.

        Args:
            code: The source code to parse (string or bytes).
            language: The programming language. If None, will try to infer from file_path.
            file_path: Optional file path (used to infer language if not provided).

        Returns:
            The root ASTNode of the parsed tree.

        Raises:
            ParseError: If parsing fails or language cannot be determined.
            ValueError: If the language is not supported.
        """
        # Determine language
        if language is None:
            if file_path is None:
                raise ParseError("Either 'language' or 'file_path' must be provided")
            language = self._language_loader.from_file_extension(file_path)
            if language is None:
                raise ParseError(f"Could not determine language from file: {file_path}")
        elif isinstance(language, str):
            try:
                language = SupportedLanguage(language.lower())
            except ValueError:
                raise ValueError(f"Unsupported language: {language}")

        # Convert code to bytes if necessary
        if isinstance(code, str):
            code_bytes = code.encode("utf-8")
        else:
            code_bytes = code

        # Get or create parser for this language
        parser = self._get_parser(language)

        # Parse the code
        try:
            tree = parser.parse(code_bytes)
        except Exception as e:
            raise ParseError(f"Failed to parse code: {e}")

        # Check for parse errors
        if tree.root_node.has_error:
            # Still return the tree, but include error information
            pass  # We'll handle partial parses gracefully

        # Extract unified AST
        extractor = get_extractor(language, code_bytes)
        ast_node = extractor.extract(tree.root_node)

        return ast_node

    def parse_file(
        self,
        file_path: Union[str, Path],
        language: Optional[Union[str, SupportedLanguage]] = None,
    ) -> ASTNode:
        """
        Parse a source file into a unified AST.

        Args:
            file_path: Path to the source file.
            language: Optional language override. If None, inferred from file extension.

        Returns:
            The root ASTNode of the parsed tree.

        Raises:
            ParseError: If parsing fails.
            FileNotFoundError: If the file does not exist.
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        # Read file
        try:
            with open(file_path, "rb") as f:
                code_bytes = f.read()
        except Exception as e:
            raise ParseError(f"Failed to read file {file_path}: {e}")

        # Parse
        return self.parse(code_bytes, language=language, file_path=str(file_path))

    def parse_to_json(
        self,
        code: Union[str, bytes],
        language: Optional[Union[str, SupportedLanguage]] = None,
        file_path: Optional[str] = None,
        indent: Optional[int] = 2,
    ) -> str:
        """
        Parse source code and return JSON representation.

        Args:
            code: The source code to parse.
            language: The programming language.
            file_path: Optional file path for language inference.
            indent: JSON indentation (None for compact output).

        Returns:
            JSON string representation of the AST.
        """
        ast = self.parse(code, language=language, file_path=file_path)
        return json.dumps(ast.to_dict(), indent=indent)

    def parse_file_to_json(
        self,
        file_path: Union[str, Path],
        language: Optional[Union[str, SupportedLanguage]] = None,
        indent: Optional[int] = 2,
    ) -> str:
        """
        Parse a source file and return JSON representation.

        Args:
            file_path: Path to the source file.
            language: Optional language override.
            indent: JSON indentation (None for compact output).

        Returns:
            JSON string representation of the AST.
        """
        ast = self.parse_file(file_path, language=language)
        return json.dumps(ast.to_dict(), indent=indent)

    def benchmark_parse(
        self,
        code: Union[str, bytes],
        language: Union[str, SupportedLanguage],
        iterations: int = 10,
    ) -> Dict[str, float]:
        """
        Benchmark parsing performance.

        Args:
            code: The source code to parse.
            language: The programming language.
            iterations: Number of iterations to run.

        Returns:
            Dictionary with timing statistics (min, max, mean, median).
        """
        times = []

        for _ in range(iterations):
            start = time.perf_counter()
            self.parse(code, language=language)
            end = time.perf_counter()
            times.append((end - start) * 1000)  # Convert to milliseconds

        times.sort()
        return {
            "min_ms": times[0],
            "max_ms": times[-1],
            "mean_ms": sum(times) / len(times),
            "median_ms": times[len(times) // 2],
            "iterations": iterations,
        }

    def _get_parser(self, language: SupportedLanguage) -> Parser:
        """
        Get or create a Tree-sitter parser for a language.

        Args:
            language: The language to get a parser for.

        Returns:
            A configured Tree-sitter Parser instance.
        """
        if language not in self._parsers:
            parser = Parser()
            ts_language = self._language_loader.get_language(language)
            parser.language = ts_language
            self._parsers[language] = parser

        return self._parsers[language]


# Convenience function for quick parsing
def parse(
    code: Union[str, bytes],
    language: str,
    file_path: Optional[str] = None,
) -> ASTNode:
    """
    Convenience function to parse code without creating a parser instance.

    Args:
        code: The source code to parse.
        language: The programming language (e.g., "python", "javascript").
        file_path: Optional file path for additional context.

    Returns:
        The root ASTNode of the parsed tree.

    Example:
        >>> from property_graph_engine.parser import parse
        >>> ast = parse("def hello(): pass", language="python")
        >>> print(ast.get_all_function_names())
        ['hello']
    """
    parser = TreeSitterParser()
    return parser.parse(code, language=language, file_path=file_path)
