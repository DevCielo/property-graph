"""
Call Graph representation and builder.
"""

from collections import defaultdict
from typing import Dict, List, Optional, Set

from property_graph_engine.ast.ast_node import ASTNode, NodeType as ASTNodeType
from property_graph_engine.graph.base_graph import BaseGraph
from property_graph_engine.graph.graph_edge import EdgeType, GraphEdge
from property_graph_engine.graph.graph_node import GraphNode, NodeType


class CallGraph(BaseGraph):
    """
    Call Graph showing function call relationships.

    The call graph represents which functions call which other functions,
    forming an interprocedural graph of the program.
    """

    def __init__(self, name: str = "CallGraph"):
        """Initialize an empty call graph."""
        super().__init__(name)
        self.functions: Dict[str, GraphNode] = {}
        self.call_sites: List[GraphNode] = []

    def add_function(self, func_name: str, node: GraphNode) -> None:
        """
        Add a function to the call graph.

        Args:
            func_name: Name of the function
            node: The graph node representing the function
        """
        self.functions[func_name] = node

    def add_call_site(self, node: GraphNode) -> None:
        """
        Add a call site to the call graph.

        Args:
            node: The graph node representing the call site
        """
        self.call_sites.append(node)

    def get_callers(self, func_name: str) -> List[str]:
        """
        Get all functions that call the specified function.

        Args:
            func_name: Name of the function

        Returns:
            List of function names that call this function
        """
        if func_name not in self.functions:
            return []

        func_node = self.functions[func_name]
        callers = []

        for edge in self.get_incoming_edges(func_node.id):
            if edge.edge_type == EdgeType.CALLS:
                caller_node = self.get_node(edge.source_id)
                if caller_node and caller_node.metadata.get("function_name"):
                    callers.append(caller_node.metadata["function_name"])

        return callers

    def get_callees(self, func_name: str) -> List[str]:
        """
        Get all functions called by the specified function.

        Args:
            func_name: Name of the function

        Returns:
            List of function names called by this function
        """
        if func_name not in self.functions:
            return []

        func_node = self.functions[func_name]
        callees = []

        for edge in self.get_outgoing_edges(func_node.id):
            if edge.edge_type == EdgeType.CALLS:
                callee_node = self.get_node(edge.target_id)
                if callee_node:
                    callee_name = callee_node.metadata.get("function_name")
                    if callee_name:
                        callees.append(callee_name)

        return callees


class CallGraphBuilder:
    """
    Builds Call Graphs from AST nodes.

    This builder extracts all function definitions and call sites from the AST
    and creates a graph showing the calling relationships.
    """

    def __init__(self):
        """Initialize the call graph builder."""
        self._node_counter = 0
        self._cg: Optional[CallGraph] = None
        self._current_function: Optional[str] = None
        self._function_nodes: Dict[str, GraphNode] = {}

    def build(self, ast: ASTNode, name: str = "CallGraph") -> CallGraph:
        """
        Build a call graph from an AST.

        Args:
            ast: The root AST node
            name: Name for the call graph

        Returns:
            The constructed call graph
        """
        self._cg = CallGraph(name)
        self._node_counter = 0
        self._current_function = None
        self._function_nodes = {}

        # First pass: collect all function definitions
        self._collect_functions(ast)

        # Second pass: build call edges
        self._build_call_edges(ast)

        return self._cg

    def _create_node(self, node_type: NodeType, metadata: dict = None) -> GraphNode:
        """Create a new graph node with a unique ID."""
        node_id = f"cg_node_{self._node_counter}"
        self._node_counter += 1
        return GraphNode(
            id=node_id,
            type=node_type,
            metadata=metadata or {},
        )

    def _add_edge(self, source_id: str, target_id: str, edge_type: EdgeType, metadata: dict = None):
        """Add an edge to the call graph."""
        edge = GraphEdge(
            source_id=source_id,
            target_id=target_id,
            edge_type=edge_type,
            metadata=metadata or {},
        )
        self._cg.add_edge(edge)

    def _collect_functions(self, ast_node: ASTNode):
        """
        First pass: collect all function definitions.

        Args:
            ast_node: Current AST node
        """
        if ast_node.type in (ASTNodeType.FUNCTION, ASTNodeType.METHOD):
            func_name = ast_node.name

            if func_name:
                # Create function node
                func_node = self._create_node(
                    NodeType.FUNCTION,
                    {
                        "function_name": func_name,
                        "label": func_name,
                        "is_async": ast_node.metadata.get("is_async", False),
                        "parameters": ast_node.metadata.get("parameters", []),
                    }
                )
                self._cg.add_node(func_node)
                self._cg.add_function(func_name, func_node)
                self._function_nodes[func_name] = func_node

        # Recurse on children
        for child in ast_node.children:
            self._collect_functions(child)

    def _build_call_edges(self, ast_node: ASTNode, current_func: Optional[str] = None):
        """
        Second pass: build call edges.

        Args:
            ast_node: Current AST node
            current_func: Name of the current function context
        """
        # Track function context
        if ast_node.type in (ASTNodeType.FUNCTION, ASTNodeType.METHOD):
            current_func = ast_node.name

        # Process call nodes
        elif ast_node.type == ASTNodeType.CALL and current_func:
            # Extract called function name
            callee_name = self._extract_callee_name(ast_node)

            if callee_name:
                # Create call site node
                call_site = self._create_node(
                    NodeType.CALL_SITE,
                    {
                        "caller": current_func,
                        "callee": callee_name,
                        "label": f"{current_func} -> {callee_name}",
                    }
                )
                self._cg.add_node(call_site)
                self._cg.add_call_site(call_site)

                # Add edge from caller function to call site
                if current_func in self._function_nodes:
                    caller_node = self._function_nodes[current_func]
                    self._add_edge(
                        caller_node.id,
                        call_site.id,
                        EdgeType.CALLS,
                        {"function": callee_name}
                    )

                # Add edge from call site to callee function (if defined)
                if callee_name in self._function_nodes:
                    callee_node = self._function_nodes[callee_name]
                    self._add_edge(
                        call_site.id,
                        callee_node.id,
                        EdgeType.CALLS,
                        {"function": callee_name}
                    )

        # Recurse on children
        for child in ast_node.children:
            self._build_call_edges(child, current_func)

    def _extract_callee_name(self, call_node: ASTNode) -> Optional[str]:
        """
        Extract the name of the called function from a call node.

        Args:
            call_node: The call AST node

        Returns:
            Name of the called function, or None
        """
        # Look for identifier child (simple function call)
        for child in call_node.children:
            if child.type == ASTNodeType.IDENTIFIER:
                return child.text or child.name

        # Could be a method call or other complex expression
        # For now, return None for complex cases
        return None


def build_call_graph(ast: ASTNode, name: str = "CallGraph") -> CallGraph:
    """
    Build a call graph from an AST.

    Args:
        ast: The root AST node
        name: Name for the call graph

    Returns:
        The constructed call graph

    Example:
        >>> from property_graph_engine.parser import parse
        >>> code = '''
        ... def foo():
        ...     bar()
        ... def bar():
        ...     pass
        ... '''
        >>> ast = parse(code, language="python")
        >>> cg = build_call_graph(ast)
        >>> print(cg.get_callees("foo"))
        ['bar']
    """
    builder = CallGraphBuilder()
    return builder.build(ast, name)
