"""
Unified AST Node representation that normalizes differences across languages.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class NodeType(str, Enum):
    """Unified node types across all supported languages."""

    # Module/File level
    MODULE = "module"

    # Declarations
    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    VARIABLE = "variable"
    PARAMETER = "parameter"

    # Statements
    RETURN = "return"
    IF = "if"
    FOR = "for"
    WHILE = "while"
    ASSIGNMENT = "assignment"
    EXPRESSION_STATEMENT = "expression_statement"

    # Expressions
    CALL = "call"
    IDENTIFIER = "identifier"
    LITERAL = "literal"
    BINARY_OP = "binary_op"
    UNARY_OP = "unary_op"

    # Imports/Exports
    IMPORT = "import"
    IMPORT_FROM = "import_from"
    EXPORT = "export"

    # Type annotations
    TYPE_ANNOTATION = "type_annotation"

    # Comments and documentation
    COMMENT = "comment"
    DOCSTRING = "docstring"

    # Other
    BLOCK = "block"
    UNKNOWN = "unknown"


@dataclass
class SourceLocation:
    """Source code location information."""

    start_line: int
    start_column: int
    end_line: int
    end_column: int
    start_byte: int
    end_byte: int

    def to_dict(self) -> Dict[str, int]:
        """Convert to dictionary."""
        return {
            "start_line": self.start_line,
            "start_column": self.start_column,
            "end_line": self.end_line,
            "end_column": self.end_column,
            "start_byte": self.start_byte,
            "end_byte": self.end_byte,
        }


@dataclass
class ASTNode:
    """
    Unified Abstract Syntax Tree node.

    This class normalizes AST representations across different languages,
    making it easier to work with multi-language codebases.
    """

    type: NodeType
    name: Optional[str] = None
    location: Optional[SourceLocation] = None
    children: List["ASTNode"] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    # Language-specific original node type
    original_type: Optional[str] = None

    # Text content (for literals, identifiers, comments, etc.)
    text: Optional[str] = None

    def add_child(self, child: "ASTNode") -> None:
        """Add a child node."""
        self.children.append(child)

    def to_dict(self) -> Dict[str, Any]:
        """
        Convert AST node to dictionary format.

        Returns:
            Dictionary representation suitable for JSON serialization.
        """
        result = {
            "type": self.type.value,
        }

        if self.name is not None:
            result["name"] = self.name

        if self.text is not None:
            result["text"] = self.text

        if self.location is not None:
            result["location"] = self.location.to_dict()

        if self.original_type is not None:
            result["original_type"] = self.original_type

        if self.metadata:
            result["metadata"] = self.metadata

        if self.children:
            result["children"] = [child.to_dict() for child in self.children]

        return result

    def find_nodes_by_type(self, node_type: NodeType) -> List["ASTNode"]:
        """
        Find all descendant nodes of a specific type.

        Args:
            node_type: The type of nodes to find.

        Returns:
            List of matching nodes.
        """
        matches = []
        if self.type == node_type:
            matches.append(self)
        for child in self.children:
            matches.extend(child.find_nodes_by_type(node_type))
        return matches

    def find_node_by_name(self, name: str) -> Optional["ASTNode"]:
        """
        Find the first descendant node with a specific name.

        Args:
            name: The name to search for.

        Returns:
            The first matching node, or None if not found.
        """
        if self.name == name:
            return self
        for child in self.children:
            result = child.find_node_by_name(name)
            if result is not None:
                return result
        return None

    def get_all_function_names(self) -> List[str]:
        """
        Get names of all functions and methods in the tree.

        Returns:
            List of function/method names.
        """
        functions = self.find_nodes_by_type(NodeType.FUNCTION)
        methods = self.find_nodes_by_type(NodeType.METHOD)
        return [
            node.name
            for node in functions + methods
            if node.name is not None
        ]

    def get_all_class_names(self) -> List[str]:
        """
        Get names of all classes in the tree.

        Returns:
            List of class names.
        """
        classes = self.find_nodes_by_type(NodeType.CLASS)
        return [node.name for node in classes if node.name is not None]

    def get_imports(self) -> List["ASTNode"]:
        """
        Get all import statements in the tree.

        Returns:
            List of import nodes.
        """
        imports = self.find_nodes_by_type(NodeType.IMPORT)
        import_froms = self.find_nodes_by_type(NodeType.IMPORT_FROM)
        return imports + import_froms

    def __repr__(self) -> str:
        """String representation for debugging."""
        name_part = f" '{self.name}'" if self.name else ""
        return f"ASTNode({self.type.value}{name_part})"
