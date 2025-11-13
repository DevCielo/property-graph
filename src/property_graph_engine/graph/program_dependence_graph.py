"""
Program Dependence Graph (PDG) representation and builder.
"""

from collections import defaultdict
from typing import Dict, List, Optional, Set, Tuple

from property_graph_engine.ast.ast_node import ASTNode, NodeType as ASTNodeType
from property_graph_engine.graph.base_graph import BaseGraph
from property_graph_engine.graph.graph_edge import EdgeType, GraphEdge
from property_graph_engine.graph.graph_node import GraphNode, NodeType


class ProgramDependenceGraph(BaseGraph):
    """
    Program Dependence Graph showing data and control dependencies.

    The PDG represents how data flows through a program and how statements
    depend on each other through variable definitions and uses.
    """

    def __init__(self, name: str = "PDG"):
        """Initialize an empty program dependence graph."""
        super().__init__(name)
        self.variable_defs: Dict[str, List[GraphNode]] = defaultdict(list)
        self.variable_uses: Dict[str, List[GraphNode]] = defaultdict(list)

    def add_variable_def(self, var_name: str, node: GraphNode) -> None:
        """
        Record a variable definition.

        Args:
            var_name: Name of the variable
            node: The node where the variable is defined
        """
        self.variable_defs[var_name].append(node)

    def add_variable_use(self, var_name: str, node: GraphNode) -> None:
        """
        Record a variable use.

        Args:
            var_name: Name of the variable
            node: The node where the variable is used
        """
        self.variable_uses[var_name].append(node)

    def get_def_use_chains(self) -> Dict[str, List[Tuple[GraphNode, GraphNode]]]:
        """
        Get all def-use chains in the graph.

        Returns:
            Dictionary mapping variable names to lists of (def, use) node pairs
        """
        chains = defaultdict(list)

        for edge in self.get_edges_by_type(EdgeType.DEF_USE):
            var_name = edge.metadata.get("variable")
            if var_name:
                def_node = self.get_node(edge.source_id)
                use_node = self.get_node(edge.target_id)
                if def_node and use_node:
                    chains[var_name].append((def_node, use_node))

        return chains


class PDGBuilder:
    """
    Builds Program Dependence Graphs from AST nodes.

    This builder performs data flow analysis including:
    - Reaching definitions analysis
    - Use-def chain construction
    - Variable dependency tracking
    """

    def __init__(self):
        """Initialize the PDG builder."""
        self._node_counter = 0
        self._pdg: Optional[ProgramDependenceGraph] = None
        self._current_defs: Dict[str, str] = {}  # var_name -> node_id
        self._ast_to_graph: Dict[int, str] = {}  # AST node id -> graph node id

    def build(self, ast: ASTNode, name: str = "PDG") -> ProgramDependenceGraph:
        """
        Build a program dependence graph from an AST.

        Args:
            ast: The root AST node
            name: Name for the PDG

        Returns:
            The constructed program dependence graph
        """
        self._pdg = ProgramDependenceGraph(name)
        self._node_counter = 0
        self._current_defs = {}
        self._ast_to_graph = {}

        # Build PDG from AST
        self._build_pdg_recursive(ast)

        return self._pdg

    def _create_node(self, node_type: NodeType, metadata: dict = None) -> GraphNode:
        """Create a new graph node with a unique ID."""
        node_id = f"pdg_node_{self._node_counter}"
        self._node_counter += 1
        return GraphNode(
            id=node_id,
            type=node_type,
            metadata=metadata or {},
        )

    def _add_edge(self, source_id: str, target_id: str, edge_type: EdgeType, metadata: dict = None):
        """Add an edge to the PDG."""
        edge = GraphEdge(
            source_id=source_id,
            target_id=target_id,
            edge_type=edge_type,
            metadata=metadata or {},
        )
        self._pdg.add_edge(edge)

    def _build_pdg_recursive(self, ast_node: ASTNode) -> Optional[str]:
        """
        Recursively build PDG from AST.

        Args:
            ast_node: Current AST node

        Returns:
            Node ID of the created graph node, or None
        """
        if ast_node.type == ASTNodeType.ASSIGNMENT:
            return self._build_assignment(ast_node)

        elif ast_node.type == ASTNodeType.FUNCTION:
            return self._build_function(ast_node)

        elif ast_node.type == ASTNodeType.CALL:
            return self._build_call(ast_node)

        elif ast_node.type == ASTNodeType.IDENTIFIER:
            return self._build_identifier_use(ast_node)

        else:
            # Process children
            for child in ast_node.children:
                self._build_pdg_recursive(child)

        return None

    def _build_assignment(self, assign_node: ASTNode) -> str:
        """
        Build PDG node for an assignment statement.

        This creates a definition node and tracks variable definitions.
        """
        # Create statement node
        stmt_node = self._create_node(
            NodeType.STATEMENT,
            {
                "label": "assignment",
                "ast_type": assign_node.type.value,
            }
        )
        self._pdg.add_node(stmt_node)

        # Find variable being assigned
        var_name = None
        for child in assign_node.children:
            if child.type == ASTNodeType.IDENTIFIER:
                var_name = child.text or child.name
                break

        if var_name:
            # Create variable definition node
            def_node = self._create_node(
                NodeType.VARIABLE_DEF,
                {
                    "variable": var_name,
                    "label": f"def: {var_name}",
                }
            )
            self._pdg.add_node(def_node)
            self._pdg.add_variable_def(var_name, def_node)

            # Link statement to definition
            self._add_edge(stmt_node.id, def_node.id, EdgeType.DATA_DEPENDENCY)

            # Update current definitions
            self._current_defs[var_name] = def_node.id

        # Process right-hand side (uses)
        self._process_expression_uses(assign_node, stmt_node.id)

        return stmt_node.id

    def _build_function(self, func_node: ASTNode) -> str:
        """Build PDG for a function."""
        # Save current defs (for nested functions)
        saved_defs = self._current_defs.copy()
        self._current_defs = {}

        # Create function node
        func_graph_node = self._create_node(
            NodeType.STATEMENT,
            {
                "label": f"function: {func_node.name or 'anonymous'}",
                "ast_type": func_node.type.value,
            }
        )
        self._pdg.add_node(func_graph_node)

        # Process parameters as definitions
        params = func_node.metadata.get("parameters", [])
        for param in params:
            param_node = self._create_node(
                NodeType.VARIABLE_DEF,
                {"variable": param, "label": f"param: {param}"}
            )
            self._pdg.add_node(param_node)
            self._pdg.add_variable_def(param, param_node)
            self._current_defs[param] = param_node.id

        # Process function body
        for child in func_node.children:
            self._build_pdg_recursive(child)

        # Restore defs
        self._current_defs = saved_defs

        return func_graph_node.id

    def _build_call(self, call_node: ASTNode) -> str:
        """Build PDG node for a function call."""
        # Create call site node
        call_site = self._create_node(
            NodeType.STATEMENT,
            {
                "label": "call",
                "ast_type": call_node.type.value,
            }
        )
        self._pdg.add_node(call_site)

        # Process arguments (uses)
        self._process_expression_uses(call_node, call_site.id)

        return call_site.id

    def _build_identifier_use(self, id_node: ASTNode) -> Optional[str]:
        """Build PDG node for a variable use."""
        var_name = id_node.text or id_node.name

        if var_name and var_name in self._current_defs:
            # Create use node
            use_node = self._create_node(
                NodeType.VARIABLE_USE,
                {"variable": var_name, "label": f"use: {var_name}"}
            )
            self._pdg.add_node(use_node)
            self._pdg.add_variable_use(var_name, use_node)

            # Link to definition (def-use edge)
            def_node_id = self._current_defs[var_name]
            self._add_edge(
                def_node_id,
                use_node.id,
                EdgeType.DEF_USE,
                {"variable": var_name}
            )

            return use_node.id

        return None

    def _process_expression_uses(self, expr_node: ASTNode, context_node_id: str):
        """
        Process all variable uses in an expression.

        Args:
            expr_node: The expression AST node
            context_node_id: ID of the node that contains this expression
        """
        # Find all identifiers in the expression
        identifiers = self._find_identifiers(expr_node)

        for id_node in identifiers:
            var_name = id_node.text or id_node.name

            if var_name and var_name in self._current_defs:
                # Create use node
                use_node = self._create_node(
                    NodeType.VARIABLE_USE,
                    {"variable": var_name, "label": f"use: {var_name}"}
                )
                self._pdg.add_node(use_node)
                self._pdg.add_variable_use(var_name, use_node)

                # Link context to use
                self._add_edge(
                    context_node_id,
                    use_node.id,
                    EdgeType.DATA_DEPENDENCY
                )

                # Link definition to use (def-use edge)
                def_node_id = self._current_defs[var_name]
                self._add_edge(
                    def_node_id,
                    use_node.id,
                    EdgeType.DEF_USE,
                    {"variable": var_name}
                )

    def _find_identifiers(self, node: ASTNode) -> List[ASTNode]:
        """
        Find all identifier nodes in an AST subtree.

        Args:
            node: Root of the subtree

        Returns:
            List of identifier nodes
        """
        identifiers = []

        if node.type == ASTNodeType.IDENTIFIER:
            identifiers.append(node)

        for child in node.children:
            identifiers.extend(self._find_identifiers(child))

        return identifiers


def build_pdg(ast: ASTNode, name: str = "PDG") -> ProgramDependenceGraph:
    """
    Build a program dependence graph from an AST.

    Args:
        ast: The root AST node
        name: Name for the PDG

    Returns:
        The constructed program dependence graph

    Example:
        >>> from property_graph_engine.parser import parse
        >>> code = "x = 5\\ny = x + 1"
        >>> ast = parse(code, language="python")
        >>> pdg = build_pdg(ast)
        >>> chains = pdg.get_def_use_chains()
    """
    builder = PDGBuilder()
    return builder.build(ast, name)
