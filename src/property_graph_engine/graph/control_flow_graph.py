"""
Control Flow Graph (CFG) representation and builder.
"""

from typing import List, Optional

from property_graph_engine.ast.ast_node import ASTNode, NodeType as ASTNodeType
from property_graph_engine.graph.base_graph import BaseGraph
from property_graph_engine.graph.graph_edge import EdgeType, GraphEdge
from property_graph_engine.graph.graph_node import GraphNode, NodeType


class ControlFlowGraph(BaseGraph):
    """
    Control Flow Graph showing possible execution paths through code.

    The CFG represents the control flow of a program with nodes representing
    basic blocks and edges representing possible control flow transitions.
    """

    def __init__(self, name: str = "CFG"):
        """Initialize an empty control flow graph."""
        super().__init__(name)
        self.entry_node: Optional[GraphNode] = None
        self.exit_node: Optional[GraphNode] = None

    def set_entry(self, node: GraphNode) -> None:
        """Set the entry node for the CFG."""
        self.entry_node = node

    def set_exit(self, node: GraphNode) -> None:
        """Set the exit node for the CFG."""
        self.exit_node = node

    def get_basic_blocks(self) -> List[GraphNode]:
        """
        Get all basic block nodes.

        Returns:
            List of basic block nodes
        """
        return self.get_nodes_by_type(NodeType.BASIC_BLOCK)

    def get_branch_nodes(self) -> List[GraphNode]:
        """
        Get all branch nodes.

        Returns:
            List of branch nodes
        """
        return self.get_nodes_by_type(NodeType.BRANCH)

    def get_loop_headers(self) -> List[GraphNode]:
        """
        Get all loop header nodes.

        Returns:
            List of loop header nodes
        """
        return self.get_nodes_by_type(NodeType.LOOP_HEADER)


class CFGBuilder:
    """
    Builds Control Flow Graphs from AST nodes.

    This builder walks the AST and creates a CFG that represents all possible
    execution paths through the code, including branches, loops, and exceptions.
    """

    def __init__(self):
        """Initialize the CFG builder."""
        self._node_counter = 0
        self._cfg: Optional[ControlFlowGraph] = None

    def build(self, ast: ASTNode, name: str = "CFG") -> ControlFlowGraph:
        """
        Build a control flow graph from an AST.

        Args:
            ast: The root AST node
            name: Name for the CFG

        Returns:
            The constructed control flow graph
        """
        self._cfg = ControlFlowGraph(name)
        self._node_counter = 0

        # Create entry and exit nodes
        entry = self._create_node(NodeType.ENTRY, {"label": "ENTRY"})
        exit_node = self._create_node(NodeType.EXIT, {"label": "EXIT"})

        self._cfg.add_node(entry)
        self._cfg.add_node(exit_node)
        self._cfg.set_entry(entry)
        self._cfg.set_exit(exit_node)

        # Build CFG from AST
        current = self._build_cfg_recursive(ast, entry.id)

        # Connect final nodes to exit
        if current:
            for node_id in current:
                self._add_edge(node_id, exit_node.id, EdgeType.CONTROL_FLOW)

        return self._cfg

    def _create_node(self, node_type: NodeType, metadata: dict = None) -> GraphNode:
        """Create a new graph node with a unique ID."""
        node_id = f"node_{self._node_counter}"
        self._node_counter += 1
        return GraphNode(
            id=node_id,
            type=node_type,
            metadata=metadata or {},
        )

    def _add_edge(self, source_id: str, target_id: str, edge_type: EdgeType, metadata: dict = None):
        """Add an edge to the CFG."""
        edge = GraphEdge(
            source_id=source_id,
            target_id=target_id,
            edge_type=edge_type,
            metadata=metadata or {},
        )
        self._cfg.add_edge(edge)

    def _build_cfg_recursive(self, ast_node: ASTNode, current_id: str) -> List[str]:
        """
        Recursively build CFG from AST.

        Args:
            ast_node: Current AST node
            current_id: ID of the current CFG node

        Returns:
            List of node IDs that are the exit points of this subtree
        """
        if ast_node.type == ASTNodeType.FUNCTION:
            return self._build_function_cfg(ast_node, current_id)

        elif ast_node.type == ASTNodeType.IF:
            return self._build_if_cfg(ast_node, current_id)

        elif ast_node.type == ASTNodeType.WHILE:
            return self._build_while_cfg(ast_node, current_id)

        elif ast_node.type == ASTNodeType.FOR:
            return self._build_for_cfg(ast_node, current_id)

        elif ast_node.type == ASTNodeType.RETURN:
            return self._build_return_cfg(ast_node, current_id)

        else:
            # Default: create a basic block for statements
            return self._build_statement_cfg(ast_node, current_id)

    def _build_function_cfg(self, func_node: ASTNode, entry_id: str) -> List[str]:
        """Build CFG for a function."""
        exit_nodes = [entry_id]

        # Process function body
        for child in func_node.children:
            if child.type == ASTNodeType.BLOCK:
                exit_nodes = self._build_block_cfg(child, exit_nodes)

        return exit_nodes

    def _build_block_cfg(self, block_node: ASTNode, entry_ids: List[str]) -> List[str]:
        """Build CFG for a block of statements."""
        current_ids = entry_ids

        for child in block_node.children:
            new_exits = []
            for current_id in current_ids:
                exits = self._build_cfg_recursive(child, current_id)
                new_exits.extend(exits)
            current_ids = new_exits

        return current_ids

    def _build_if_cfg(self, if_node: ASTNode, current_id: str) -> List[str]:
        """Build CFG for if statement."""
        # Create branch node
        branch_node = self._create_node(
            NodeType.BRANCH,
            {"label": "if", "ast_type": if_node.type.value}
        )
        self._cfg.add_node(branch_node)
        self._add_edge(current_id, branch_node.id, EdgeType.CONTROL_FLOW)

        exit_nodes = []

        # Process children to find then/else blocks
        then_block = None
        else_block = None

        for i, child in enumerate(if_node.children):
            # First block-like child is the 'then' branch
            if child.type == ASTNodeType.BLOCK and then_block is None:
                then_block = child
            # Second block-like child is the 'else' branch
            elif child.type == ASTNodeType.BLOCK and else_block is None:
                else_block = child

        # Build true branch
        if then_block:
            then_exits = self._build_block_cfg(then_block, [branch_node.id])
            # Mark as true branch
            if then_exits:
                # Update first edge to be TRUE_BRANCH
                edges = self._cfg.get_outgoing_edges(branch_node.id)
                if edges:
                    edges[0].edge_type = EdgeType.TRUE_BRANCH
            exit_nodes.extend(then_exits)
        else:
            # No then block, just pass through
            exit_nodes.append(branch_node.id)

        # Build false branch
        if else_block:
            else_exits = self._build_block_cfg(else_block, [branch_node.id])
            # Mark as false branch
            edges = self._cfg.get_outgoing_edges(branch_node.id)
            if len(edges) > 1:
                edges[-1].edge_type = EdgeType.FALSE_BRANCH
            exit_nodes.extend(else_exits)
        else:
            # No else block, create fall-through edge
            exit_nodes.append(branch_node.id)

        return exit_nodes

    def _build_while_cfg(self, while_node: ASTNode, current_id: str) -> List[str]:
        """Build CFG for while loop."""
        # Create loop header
        loop_header = self._create_node(
            NodeType.LOOP_HEADER,
            {"label": "while", "ast_type": while_node.type.value}
        )
        self._cfg.add_node(loop_header)
        self._add_edge(current_id, loop_header.id, EdgeType.CONTROL_FLOW)

        # Process loop body
        body_block = None
        for child in while_node.children:
            if child.type == ASTNodeType.BLOCK:
                body_block = child
                break

        if body_block:
            body_exits = self._build_block_cfg(body_block, [loop_header.id])
            # Add back edges
            for exit_id in body_exits:
                self._add_edge(exit_id, loop_header.id, EdgeType.LOOP_BACK)

        # Loop exit (false condition)
        return [loop_header.id]

    def _build_for_cfg(self, for_node: ASTNode, current_id: str) -> List[str]:
        """Build CFG for for loop."""
        # Create loop header
        loop_header = self._create_node(
            NodeType.LOOP_HEADER,
            {"label": "for", "ast_type": for_node.type.value}
        )
        self._cfg.add_node(loop_header)
        self._add_edge(current_id, loop_header.id, EdgeType.CONTROL_FLOW)

        # Process loop body
        body_block = None
        for child in for_node.children:
            if child.type == ASTNodeType.BLOCK:
                body_block = child
                break

        if body_block:
            body_exits = self._build_block_cfg(body_block, [loop_header.id])
            # Add back edges
            for exit_id in body_exits:
                self._add_edge(exit_id, loop_header.id, EdgeType.LOOP_BACK)

        # Loop exit
        return [loop_header.id]

    def _build_return_cfg(self, return_node: ASTNode, current_id: str) -> List[str]:
        """Build CFG for return statement."""
        return_block = self._create_node(
            NodeType.BASIC_BLOCK,
            {"label": "return", "ast_type": return_node.type.value}
        )
        self._cfg.add_node(return_block)
        self._add_edge(current_id, return_block.id, EdgeType.CONTROL_FLOW)

        # Return edges go directly to exit
        if self._cfg.exit_node:
            self._add_edge(return_block.id, self._cfg.exit_node.id, EdgeType.RETURN)

        # Return statements don't have successors in normal flow
        return []

    def _build_statement_cfg(self, stmt_node: ASTNode, current_id: str) -> List[str]:
        """Build CFG for a regular statement."""
        # Create basic block for the statement
        stmt_block = self._create_node(
            NodeType.BASIC_BLOCK,
            {"label": stmt_node.type.value, "ast_type": stmt_node.type.value}
        )
        self._cfg.add_node(stmt_block)
        self._add_edge(current_id, stmt_block.id, EdgeType.CONTROL_FLOW)

        return [stmt_block.id]


def build_cfg(ast: ASTNode, name: str = "CFG") -> ControlFlowGraph:
    """
    Build a control flow graph from an AST.

    Args:
        ast: The root AST node
        name: Name for the CFG

    Returns:
        The constructed control flow graph

    Example:
        >>> from property_graph_engine.parser import parse
        >>> code = "if x > 0:\\n    print(x)\\nelse:\\n    print(-x)"
        >>> ast = parse(code, language="python")
        >>> cfg = build_cfg(ast)
        >>> print(len(cfg.nodes))
    """
    builder = CFGBuilder()
    return builder.build(ast, name)
