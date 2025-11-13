"""
Visualization utilities for program analysis graphs using Graphviz.
"""

from pathlib import Path
from typing import Optional

from property_graph_engine.graph.base_graph import BaseGraph
from property_graph_engine.graph.call_graph import CallGraph
from property_graph_engine.graph.control_flow_graph import ControlFlowGraph
from property_graph_engine.graph.graph_edge import EdgeType
from property_graph_engine.graph.graph_node import NodeType
from property_graph_engine.graph.program_dependence_graph import ProgramDependenceGraph


class GraphvizVisualizer:
    """
    Generates Graphviz DOT format visualizations for program analysis graphs.
    """

    # Color schemes for different node types
    NODE_COLORS = {
        NodeType.ENTRY: "#90EE90",  # Light green
        NodeType.EXIT: "#FFB6C1",  # Light pink
        NodeType.BASIC_BLOCK: "#ADD8E6",  # Light blue
        NodeType.BRANCH: "#FFD700",  # Gold
        NodeType.LOOP_HEADER: "#FF69B4",  # Hot pink
        NodeType.STATEMENT: "#E0E0E0",  # Light gray
        NodeType.VARIABLE_DEF: "#98FB98",  # Pale green
        NodeType.VARIABLE_USE: "#FFDAB9",  # Peach
        NodeType.FUNCTION: "#87CEEB",  # Sky blue
        NodeType.CALL_SITE: "#DDA0DD",  # Plum
    }

    # Edge styles for different edge types
    EDGE_STYLES = {
        EdgeType.CONTROL_FLOW: {"style": "solid", "color": "black"},
        EdgeType.TRUE_BRANCH: {"style": "solid", "color": "green", "label": "T"},
        EdgeType.FALSE_BRANCH: {"style": "solid", "color": "red", "label": "F"},
        EdgeType.LOOP_BACK: {"style": "dashed", "color": "blue"},
        EdgeType.RETURN: {"style": "dotted", "color": "purple"},
        EdgeType.DATA_DEPENDENCY: {"style": "solid", "color": "orange"},
        EdgeType.DEF_USE: {"style": "solid", "color": "darkgreen", "arrowhead": "open"},
        EdgeType.CALLS: {"style": "solid", "color": "darkblue"},
    }

    def __init__(self):
        """Initialize the visualizer."""
        pass

    def visualize_cfg(self, cfg: ControlFlowGraph, output_file: str = None) -> str:
        """
        Generate Graphviz DOT representation of a Control Flow Graph.

        Args:
            cfg: The control flow graph to visualize
            output_file: Optional output file path for DOT format

        Returns:
            DOT format string
        """
        lines = []
        lines.append(f"digraph {cfg.name} {{")
        lines.append("    rankdir=TB;")
        lines.append("    node [shape=box, style=filled];")
        lines.append("")

        # Add nodes
        for node in cfg.nodes.values():
            color = self.NODE_COLORS.get(node.type, "#FFFFFF")
            label = node.metadata.get("label", node.id)
            shape = "ellipse" if node.type in (NodeType.ENTRY, NodeType.EXIT) else "box"
            lines.append(
                f'    {node.id} [label="{label}", fillcolor="{color}", shape={shape}];'
            )

        lines.append("")

        # Add edges
        for edge in cfg.edges:
            style = self.EDGE_STYLES.get(edge.edge_type, {})
            attrs = []

            if "color" in style:
                attrs.append(f'color="{style["color"]}"')
            if "style" in style:
                attrs.append(f'style={style["style"]}')
            if "label" in style:
                attrs.append(f'label="{style["label"]}"')

            attr_str = ", ".join(attrs) if attrs else ""
            lines.append(f"    {edge.source_id} -> {edge.target_id} [{attr_str}];")

        lines.append("}")

        dot_string = "\n".join(lines)

        if output_file:
            Path(output_file).write_text(dot_string)

        return dot_string

    def visualize_pdg(self, pdg: ProgramDependenceGraph, output_file: str = None) -> str:
        """
        Generate Graphviz DOT representation of a Program Dependence Graph.

        Args:
            pdg: The program dependence graph to visualize
            output_file: Optional output file path for DOT format

        Returns:
            DOT format string
        """
        lines = []
        lines.append(f"digraph {pdg.name} {{")
        lines.append("    rankdir=TB;")
        lines.append("    node [shape=box, style=filled];")
        lines.append("")

        # Add nodes
        for node in pdg.nodes.values():
            color = self.NODE_COLORS.get(node.type, "#FFFFFF")
            label = node.metadata.get("label", node.id)

            # Different shapes for different node types
            if node.type == NodeType.VARIABLE_DEF:
                shape = "box"
            elif node.type == NodeType.VARIABLE_USE:
                shape = "ellipse"
            else:
                shape = "box"

            lines.append(
                f'    {node.id} [label="{label}", fillcolor="{color}", shape={shape}];'
            )

        lines.append("")

        # Add edges
        for edge in pdg.edges:
            style = self.EDGE_STYLES.get(edge.edge_type, {})
            attrs = []

            if "color" in style:
                attrs.append(f'color="{style["color"]}"')
            if "style" in style:
                attrs.append(f'style={style["style"]}')
            if "arrowhead" in style:
                attrs.append(f'arrowhead={style["arrowhead"]}')

            # Add variable name for def-use edges
            if edge.edge_type == EdgeType.DEF_USE:
                var_name = edge.metadata.get("variable", "")
                if var_name:
                    attrs.append(f'label="{var_name}"')

            attr_str = ", ".join(attrs) if attrs else ""
            lines.append(f"    {edge.source_id} -> {edge.target_id} [{attr_str}];")

        lines.append("}")

        dot_string = "\n".join(lines)

        if output_file:
            Path(output_file).write_text(dot_string)

        return dot_string

    def visualize_call_graph(self, cg: CallGraph, output_file: str = None) -> str:
        """
        Generate Graphviz DOT representation of a Call Graph.

        Args:
            cg: The call graph to visualize
            output_file: Optional output file path for DOT format

        Returns:
            DOT format string
        """
        lines = []
        lines.append(f"digraph {cg.name} {{")
        lines.append("    rankdir=LR;")
        lines.append("    node [shape=box, style=filled];")
        lines.append("")

        # Add nodes
        for node in cg.nodes.values():
            color = self.NODE_COLORS.get(node.type, "#FFFFFF")
            label = node.metadata.get("label", node.id)

            if node.type == NodeType.FUNCTION:
                shape = "box"
                style = "filled,rounded"
            else:  # CALL_SITE
                shape = "ellipse"
                style = "filled"

            lines.append(
                f'    {node.id} [label="{label}", fillcolor="{color}", shape={shape}, style="{style}"];'
            )

        lines.append("")

        # Add edges
        for edge in cg.edges:
            style = self.EDGE_STYLES.get(edge.edge_type, {})
            attrs = []

            if "color" in style:
                attrs.append(f'color="{style["color"]}"')
            if "style" in style:
                attrs.append(f'style={style["style"]}')

            attr_str = ", ".join(attrs) if attrs else ""
            lines.append(f"    {edge.source_id} -> {edge.target_id} [{attr_str}];")

        lines.append("}")

        dot_string = "\n".join(lines)

        if output_file:
            Path(output_file).write_text(dot_string)

        return dot_string

    def visualize(self, graph: BaseGraph, output_file: str = None) -> str:
        """
        Automatically visualize any graph type.

        Args:
            graph: The graph to visualize
            output_file: Optional output file path for DOT format

        Returns:
            DOT format string
        """
        if isinstance(graph, ControlFlowGraph):
            return self.visualize_cfg(graph, output_file)
        elif isinstance(graph, ProgramDependenceGraph):
            return self.visualize_pdg(graph, output_file)
        elif isinstance(graph, CallGraph):
            return self.visualize_call_graph(graph, output_file)
        else:
            raise ValueError(f"Unknown graph type: {type(graph)}")


def visualize_graph(graph: BaseGraph, output_file: str = None, render: bool = False) -> str:
    """
    Visualize a program analysis graph using Graphviz.

    Args:
        graph: The graph to visualize (CFG, PDG, or CallGraph)
        output_file: Optional file path to save DOT format
        render: If True and graphviz is installed, also render to PDF

    Returns:
        DOT format string

    Example:
        >>> from property_graph_engine.parser import parse
        >>> from property_graph_engine.graph import build_cfg, visualize_graph
        >>> code = "if x > 0:\\n    print(x)"
        >>> ast = parse(code, language="python")
        >>> cfg = build_cfg(ast)
        >>> dot = visualize_graph(cfg, "cfg.dot")
    """
    visualizer = GraphvizVisualizer()
    dot_string = visualizer.visualize(graph, output_file)

    if render and output_file:
        try:
            import subprocess

            # Try to render with graphviz if available
            base_name = output_file.rsplit(".", 1)[0]
            subprocess.run(["dot", "-Tpdf", output_file, "-o", f"{base_name}.pdf"], check=True)
            subprocess.run(["dot", "-Tpng", output_file, "-o", f"{base_name}.png"], check=True)
        except (ImportError, subprocess.CalledProcessError, FileNotFoundError):
            # Graphviz not installed or rendering failed
            pass

    return dot_string
