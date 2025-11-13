"""
Semantic extractors for converting Tree-sitter nodes to unified AST nodes.

This module contains language-specific extractors that convert Tree-sitter
parse trees into our unified AST representation.
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Set

from tree_sitter import Node

from property_graph_engine.ast.ast_node import ASTNode, NodeType, SourceLocation
from property_graph_engine.parser.language_loader import SupportedLanguage


class BaseExtractor(ABC):
    """
    Base class for language-specific semantic extractors.

    Subclasses implement language-specific logic for extracting
    semantic information from Tree-sitter parse trees.
    """

    def __init__(self, source_code: bytes):
        """
        Initialize the extractor.

        Args:
            source_code: The source code being parsed (as bytes).
        """
        self.source_code = source_code

    def extract(self, tree_sitter_node: Node) -> ASTNode:
        """
        Extract a unified AST from a Tree-sitter node.

        Args:
            tree_sitter_node: The Tree-sitter root node.

        Returns:
            A unified ASTNode tree.
        """
        return self._convert_node(tree_sitter_node)

    def _convert_node(self, ts_node: Node) -> ASTNode:
        """
        Convert a Tree-sitter node to a unified AST node.

        Args:
            ts_node: The Tree-sitter node to convert.

        Returns:
            A unified ASTNode.
        """
        node_type = self._map_node_type(ts_node)
        name = self._extract_name(ts_node)
        text = self._extract_text(ts_node)
        location = self._extract_location(ts_node)
        metadata = self._extract_metadata(ts_node)

        ast_node = ASTNode(
            type=node_type,
            name=name,
            text=text,
            location=location,
            metadata=metadata,
            original_type=ts_node.type,
        )

        # Recursively convert children
        for child in ts_node.children:
            if not self._should_skip_node(child):
                child_node = self._convert_node(child)
                ast_node.add_child(child_node)

        return ast_node

    @abstractmethod
    def _map_node_type(self, ts_node: Node) -> NodeType:
        """Map Tree-sitter node type to unified NodeType."""
        pass

    def _extract_name(self, ts_node: Node) -> Optional[str]:
        """Extract the name of a node (for functions, classes, variables)."""
        # Try to find a 'name' child node
        for child in ts_node.children:
            if child.type == "identifier" or child.type == "name":
                return self._get_node_text(child)
        return None

    def _extract_text(self, ts_node: Node) -> Optional[str]:
        """Extract text content for literals, identifiers, etc."""
        if ts_node.type in ("identifier", "string", "number", "comment"):
            return self._get_node_text(ts_node)
        return None

    def _extract_location(self, ts_node: Node) -> SourceLocation:
        """Extract source location information."""
        return SourceLocation(
            start_line=ts_node.start_point[0] + 1,  # Convert to 1-indexed
            start_column=ts_node.start_point[1],
            end_line=ts_node.end_point[0] + 1,
            end_column=ts_node.end_point[1],
            start_byte=ts_node.start_byte,
            end_byte=ts_node.end_byte,
        )

    def _extract_metadata(self, ts_node: Node) -> Dict:
        """Extract additional metadata from the node."""
        return {
            "is_named": ts_node.is_named,
            "has_error": ts_node.has_error,
        }

    def _get_node_text(self, ts_node: Node) -> str:
        """Get the text content of a Tree-sitter node."""
        return self.source_code[ts_node.start_byte:ts_node.end_byte].decode("utf-8")

    def _should_skip_node(self, ts_node: Node) -> bool:
        """Determine if a node should be skipped (e.g., punctuation)."""
        # Skip unnamed nodes like punctuation
        if not ts_node.is_named:
            return True
        # Skip comment nodes if we're not specifically processing them
        # (can be customized based on needs)
        return False


class PythonExtractor(BaseExtractor):
    """Extractor for Python source code."""

    def _map_node_type(self, ts_node: Node) -> NodeType:
        """Map Python Tree-sitter node types to unified types."""
        type_map = {
            "module": NodeType.MODULE,
            "function_definition": NodeType.FUNCTION,
            "class_definition": NodeType.CLASS,
            "decorated_definition": NodeType.FUNCTION,  # Could be function or class
            "assignment": NodeType.ASSIGNMENT,
            "expression_statement": NodeType.EXPRESSION_STATEMENT,
            "return_statement": NodeType.RETURN,
            "if_statement": NodeType.IF,
            "for_statement": NodeType.FOR,
            "while_statement": NodeType.WHILE,
            "call": NodeType.CALL,
            "identifier": NodeType.IDENTIFIER,
            "string": NodeType.LITERAL,
            "integer": NodeType.LITERAL,
            "float": NodeType.LITERAL,
            "true": NodeType.LITERAL,
            "false": NodeType.LITERAL,
            "none": NodeType.LITERAL,
            "binary_operator": NodeType.BINARY_OP,
            "unary_operator": NodeType.UNARY_OP,
            "import_statement": NodeType.IMPORT,
            "import_from_statement": NodeType.IMPORT_FROM,
            "comment": NodeType.COMMENT,
            "block": NodeType.BLOCK,
            "parameters": NodeType.PARAMETER,
            "type_annotation": NodeType.TYPE_ANNOTATION,
        }
        return type_map.get(ts_node.type, NodeType.UNKNOWN)

    def _extract_name(self, ts_node: Node) -> Optional[str]:
        """Extract name for Python nodes."""
        if ts_node.type in ("function_definition", "class_definition"):
            for child in ts_node.children:
                if child.type == "identifier":
                    return self._get_node_text(child)

        elif ts_node.type == "decorated_definition":
            # For decorated definitions, find the actual definition
            for child in ts_node.children:
                if child.type in ("function_definition", "class_definition"):
                    return self._extract_name(child)

        return super()._extract_name(ts_node)

    def _extract_metadata(self, ts_node: Node) -> Dict:
        """Extract Python-specific metadata."""
        metadata = super()._extract_metadata(ts_node)

        if ts_node.type == "function_definition":
            metadata["is_async"] = self._is_async_function(ts_node)
            metadata["parameters"] = self._extract_parameters(ts_node)
            metadata["return_type"] = self._extract_return_type(ts_node)
            metadata["docstring"] = self._extract_docstring(ts_node)

        elif ts_node.type == "class_definition":
            metadata["bases"] = self._extract_base_classes(ts_node)
            metadata["docstring"] = self._extract_docstring(ts_node)

        elif ts_node.type in ("import_statement", "import_from_statement"):
            metadata["imports"] = self._extract_import_names(ts_node)

        return metadata

    def _is_async_function(self, ts_node: Node) -> bool:
        """Check if a function is async."""
        for child in ts_node.children:
            if child.type == "async":
                return True
        return False

    def _extract_parameters(self, ts_node: Node) -> List[str]:
        """Extract function parameters."""
        params = []
        for child in ts_node.children:
            if child.type == "parameters":
                for param in child.children:
                    if param.type == "identifier":
                        params.append(self._get_node_text(param))
                    elif param.type == "typed_parameter":
                        for p in param.children:
                            if p.type == "identifier":
                                params.append(self._get_node_text(p))
                                break
        return params

    def _extract_return_type(self, ts_node: Node) -> Optional[str]:
        """Extract return type annotation."""
        for child in ts_node.children:
            if child.type == "type":
                return self._get_node_text(child)
        return None

    def _extract_docstring(self, ts_node: Node) -> Optional[str]:
        """Extract docstring from a function or class."""
        # Python docstrings are the first expression_statement with a string
        for child in ts_node.children:
            if child.type == "block":
                for stmt in child.children:
                    if stmt.type == "expression_statement":
                        for expr in stmt.children:
                            if expr.type == "string":
                                return self._get_node_text(expr).strip("'\"")
                        break
        return None

    def _extract_base_classes(self, ts_node: Node) -> List[str]:
        """Extract base classes for a class definition."""
        bases = []
        for child in ts_node.children:
            if child.type == "argument_list":
                for arg in child.children:
                    if arg.type == "identifier":
                        bases.append(self._get_node_text(arg))
        return bases

    def _extract_import_names(self, ts_node: Node) -> List[str]:
        """Extract imported names."""
        imports = []
        if ts_node.type == "import_statement":
            for child in ts_node.children:
                if child.type == "dotted_name" or child.type == "identifier":
                    imports.append(self._get_node_text(child))
        elif ts_node.type == "import_from_statement":
            for child in ts_node.children:
                if child.type == "dotted_name":
                    # Module being imported from
                    continue
                elif child.type == "identifier":
                    imports.append(self._get_node_text(child))
        return imports


class JavaScriptExtractor(BaseExtractor):
    """Extractor for JavaScript and TypeScript source code."""

    def _map_node_type(self, ts_node: Node) -> NodeType:
        """Map JavaScript/TypeScript node types to unified types."""
        type_map = {
            "program": NodeType.MODULE,
            "function_declaration": NodeType.FUNCTION,
            "function": NodeType.FUNCTION,
            "arrow_function": NodeType.FUNCTION,
            "method_definition": NodeType.METHOD,
            "class_declaration": NodeType.CLASS,
            "class": NodeType.CLASS,
            "variable_declaration": NodeType.VARIABLE,
            "lexical_declaration": NodeType.VARIABLE,
            "assignment_expression": NodeType.ASSIGNMENT,
            "expression_statement": NodeType.EXPRESSION_STATEMENT,
            "return_statement": NodeType.RETURN,
            "if_statement": NodeType.IF,
            "for_statement": NodeType.FOR,
            "for_in_statement": NodeType.FOR,
            "while_statement": NodeType.WHILE,
            "call_expression": NodeType.CALL,
            "identifier": NodeType.IDENTIFIER,
            "string": NodeType.LITERAL,
            "number": NodeType.LITERAL,
            "true": NodeType.LITERAL,
            "false": NodeType.LITERAL,
            "null": NodeType.LITERAL,
            "undefined": NodeType.LITERAL,
            "binary_expression": NodeType.BINARY_OP,
            "unary_expression": NodeType.UNARY_OP,
            "import_statement": NodeType.IMPORT,
            "export_statement": NodeType.EXPORT,
            "comment": NodeType.COMMENT,
            "statement_block": NodeType.BLOCK,
            "type_annotation": NodeType.TYPE_ANNOTATION,
        }
        return type_map.get(ts_node.type, NodeType.UNKNOWN)

    def _extract_name(self, ts_node: Node) -> Optional[str]:
        """Extract name for JavaScript/TypeScript nodes."""
        if ts_node.type in ("function_declaration", "class_declaration"):
            for child in ts_node.children:
                if child.type == "identifier":
                    return self._get_node_text(child)

        elif ts_node.type == "method_definition":
            for child in ts_node.children:
                if child.type == "property_identifier":
                    return self._get_node_text(child)

        elif ts_node.type == "variable_declarator":
            for child in ts_node.children:
                if child.type == "identifier":
                    return self._get_node_text(child)

        return super()._extract_name(ts_node)

    def _extract_metadata(self, ts_node: Node) -> Dict:
        """Extract JavaScript/TypeScript-specific metadata."""
        metadata = super()._extract_metadata(ts_node)

        if ts_node.type in ("function_declaration", "function", "arrow_function", "method_definition"):
            metadata["is_async"] = self._is_async_function(ts_node)
            metadata["parameters"] = self._extract_parameters(ts_node)
            metadata["return_type"] = self._extract_return_type(ts_node)

        elif ts_node.type in ("class_declaration", "class"):
            metadata["extends"] = self._extract_extends(ts_node)

        elif ts_node.type == "import_statement":
            metadata["imports"] = self._extract_import_info(ts_node)

        elif ts_node.type == "export_statement":
            metadata["exports"] = self._extract_export_info(ts_node)

        return metadata

    def _is_async_function(self, ts_node: Node) -> bool:
        """Check if a function is async."""
        for child in ts_node.children:
            if child.type == "async":
                return True
        return False

    def _extract_parameters(self, ts_node: Node) -> List[str]:
        """Extract function parameters."""
        params = []
        for child in ts_node.children:
            if child.type == "formal_parameters":
                for param in child.children:
                    if param.type == "identifier":
                        params.append(self._get_node_text(param))
                    elif param.type in ("required_parameter", "optional_parameter"):
                        for p in param.children:
                            if p.type == "identifier":
                                params.append(self._get_node_text(p))
                                break
        return params

    def _extract_return_type(self, ts_node: Node) -> Optional[str]:
        """Extract return type annotation (TypeScript)."""
        for child in ts_node.children:
            if child.type == "type_annotation":
                return self._get_node_text(child)
        return None

    def _extract_extends(self, ts_node: Node) -> Optional[str]:
        """Extract the extended class."""
        for child in ts_node.children:
            if child.type == "class_heritage":
                for heritage in child.children:
                    if heritage.type == "identifier":
                        return self._get_node_text(heritage)
        return None

    def _extract_import_info(self, ts_node: Node) -> Dict:
        """Extract import information."""
        info = {"source": None, "names": []}
        for child in ts_node.children:
            if child.type == "string":
                info["source"] = self._get_node_text(child).strip("'\"")
            elif child.type == "import_clause":
                for clause_child in child.children:
                    if clause_child.type == "identifier":
                        info["names"].append(self._get_node_text(clause_child))
                    elif clause_child.type == "named_imports":
                        for import_spec in clause_child.children:
                            if import_spec.type == "import_specifier":
                                for spec_child in import_spec.children:
                                    if spec_child.type == "identifier":
                                        info["names"].append(self._get_node_text(spec_child))
                                        break
        return info

    def _extract_export_info(self, ts_node: Node) -> Dict:
        """Extract export information."""
        info = {"type": "unknown", "names": []}
        for child in ts_node.children:
            if child.type in ("function_declaration", "class_declaration"):
                info["type"] = "declaration"
                name = self._extract_name(child)
                if name:
                    info["names"].append(name)
        return info


def get_extractor(language: SupportedLanguage, source_code: bytes) -> BaseExtractor:
    """
    Get the appropriate extractor for a language.

    Args:
        language: The programming language.
        source_code: The source code being parsed.

    Returns:
        An instance of the appropriate extractor.
    """
    if language == SupportedLanguage.PYTHON:
        return PythonExtractor(source_code)
    elif language in (SupportedLanguage.JAVASCRIPT, SupportedLanguage.TYPESCRIPT, SupportedLanguage.TSX):
        return JavaScriptExtractor(source_code)
    else:
        raise ValueError(f"No extractor available for language: {language}")
