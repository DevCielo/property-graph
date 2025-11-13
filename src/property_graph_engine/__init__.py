"""
Property Graph Engine - A robust source code parser and graph analysis system.

This library provides tools for parsing source code into abstract syntax trees (ASTs)
and converting them into property graphs for analysis.
"""

__version__ = "0.1.0"

from property_graph_engine.parser.tree_sitter_parser import TreeSitterParser
from property_graph_engine.ast.ast_node import ASTNode

__all__ = ["TreeSitterParser", "ASTNode", "__version__"]
