"""
Code Property Graph (CPG) implementation using NetworkX.

This module provides the main CodePropertyGraph class that unifies AST, CFG, PDG,
and Call Graph information into a single property graph.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import networkx as nx

from property_graph_engine.cpg.cpg_schema import (
    CPGEdgeType,
    CPGNodeType,
    EdgeProperty,
    NodeProperty,
)


class CodePropertyGraph:
    """
    Unified Code Property Graph combining multiple analysis layers.

    This class uses NetworkX to store a directed multi-graph that represents
    the complete code property graph including AST, control flow, data flow,
    and call relationships.
    """

    def __init__(self, name: str = "CPG"):
        """
        Initialize an empty Code Property Graph.

        Args:
            name: Name/identifier for this CPG
        """
        self.name = name
        self.graph = nx.MultiDiGraph()
        self._node_counter = 0
        self._file_nodes: Dict[str, str] = {}  # file_path -> node_id
        self._function_nodes: Dict[str, str] = {}  # function_name -> node_id
        self._module_nodes: Dict[str, str] = {}  # module_name -> node_id

    def add_node(
        self, node_type: CPGNodeType, properties: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Add a node to the CPG.

        Args:
            node_type: Type of the node
            properties: Optional properties for the node

        Returns:
            The ID of the created node
        """
        node_id = f"cpg_node_{self._node_counter}"
        self._node_counter += 1

        node_props = {
            NodeProperty.ID: node_id,
            NodeProperty.TYPE: node_type.value,
        }

        if properties:
            node_props.update(properties)

        self.graph.add_node(node_id, **node_props)

        # Track specific node types
        if node_type == CPGNodeType.FILE and NodeProperty.FILE_PATH in node_props:
            self._file_nodes[node_props[NodeProperty.FILE_PATH]] = node_id

        if node_type in (CPGNodeType.FUNCTION, CPGNodeType.METHOD):
            if NodeProperty.NAME in node_props:
                func_name = node_props[NodeProperty.NAME]
                # Store with file path qualifier if available
                file_path = node_props.get(NodeProperty.FILE_PATH, "")
                qualified_name = f"{file_path}::{func_name}" if file_path else func_name
                self._function_nodes[qualified_name] = node_id

        if node_type == CPGNodeType.MODULE and NodeProperty.MODULE_NAME in node_props:
            self._module_nodes[node_props[NodeProperty.MODULE_NAME]] = node_id

        return node_id

    def add_edge(
        self,
        source_id: str,
        target_id: str,
        edge_type: CPGEdgeType,
        properties: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Add an edge to the CPG.

        Args:
            source_id: ID of the source node
            target_id: ID of the target node
            edge_type: Type of the edge
            properties: Optional properties for the edge
        """
        edge_props = {
            EdgeProperty.TYPE: edge_type.value,
        }

        if properties:
            edge_props.update(properties)

        self.graph.add_edge(source_id, target_id, **edge_props)

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a node's properties.

        Args:
            node_id: ID of the node

        Returns:
            Dictionary of node properties, or None if not found
        """
        if node_id in self.graph:
            return dict(self.graph.nodes[node_id])
        return None

    def get_nodes_by_type(self, node_type: CPGNodeType) -> List[str]:
        """
        Get all node IDs of a specific type.

        Args:
            node_type: The type of nodes to retrieve

        Returns:
            List of node IDs
        """
        return [
            node_id
            for node_id, data in self.graph.nodes(data=True)
            if data.get(NodeProperty.TYPE) == node_type.value
        ]

    def get_edges_by_type(
        self, edge_type: CPGEdgeType
    ) -> List[tuple[str, str, Dict[str, Any]]]:
        """
        Get all edges of a specific type.

        Args:
            edge_type: The type of edges to retrieve

        Returns:
            List of (source_id, target_id, properties) tuples
        """
        return [
            (u, v, data)
            for u, v, data in self.graph.edges(data=True)
            if data.get(EdgeProperty.TYPE) == edge_type.value
        ]

    def get_successors(self, node_id: str) -> List[str]:
        """Get all successor node IDs."""
        if node_id in self.graph:
            return list(self.graph.successors(node_id))
        return []

    def get_predecessors(self, node_id: str) -> List[str]:
        """Get all predecessor node IDs."""
        if node_id in self.graph:
            return list(self.graph.predecessors(node_id))
        return []

    def get_file_node(self, file_path: str) -> Optional[str]:
        """Get the node ID for a file."""
        return self._file_nodes.get(file_path)

    def get_function_node(self, function_name: str, file_path: Optional[str] = None) -> Optional[str]:
        """Get the node ID for a function."""
        if file_path:
            qualified_name = f"{file_path}::{function_name}"
            return self._function_nodes.get(qualified_name)
        return self._function_nodes.get(function_name)

    def get_module_node(self, module_name: str) -> Optional[str]:
        """Get the node ID for a module."""
        return self._module_nodes.get(module_name)

    def query_calls(self, function_name: str) -> List[str]:
        """
        Query all functions called by the specified function.

        Args:
            function_name: Name of the function

        Returns:
            List of called function names
        """
        func_node_id = self._function_nodes.get(function_name)
        if not func_node_id:
            return []

        called_functions = []
        for _, target_id, edge_data in self.graph.out_edges(func_node_id, data=True):
            if edge_data.get(EdgeProperty.TYPE) == CPGEdgeType.CALLS.value:
                target_node = self.get_node(target_id)
                if target_node and target_node.get(NodeProperty.NAME):
                    called_functions.append(target_node[NodeProperty.NAME])

        return called_functions

    def query_called_by(self, function_name: str) -> List[str]:
        """
        Query all functions that call the specified function.

        Args:
            function_name: Name of the function

        Returns:
            List of caller function names
        """
        func_node_id = self._function_nodes.get(function_name)
        if not func_node_id:
            return []

        caller_functions = []
        for source_id, _, edge_data in self.graph.in_edges(func_node_id, data=True):
            if edge_data.get(EdgeProperty.TYPE) == CPGEdgeType.CALLS.value:
                source_node = self.get_node(source_id)
                if source_node and source_node.get(NodeProperty.NAME):
                    caller_functions.append(source_node[NodeProperty.NAME])

        return caller_functions

    def query_functions_in_file(self, file_path: str) -> List[str]:
        """
        Get all functions defined in a file.

        Args:
            file_path: Path to the file

        Returns:
            List of function names
        """
        file_node_id = self.get_file_node(file_path)
        if not file_node_id:
            return []

        functions = []
        for _, target_id, edge_data in self.graph.out_edges(file_node_id, data=True):
            if edge_data.get(EdgeProperty.TYPE) == CPGEdgeType.CONTAINS.value:
                target_node = self.get_node(target_id)
                if target_node and target_node.get(NodeProperty.TYPE) in (
                    CPGNodeType.FUNCTION.value,
                    CPGNodeType.METHOD.value,
                ):
                    functions.append(target_node.get(NodeProperty.NAME, ""))

        return [f for f in functions if f]

    def to_dict(self) -> Dict[str, Any]:
        """
        Export the CPG to a dictionary.

        Returns:
            Dictionary representation of the CPG
        """
        nodes = []
        for node_id, data in self.graph.nodes(data=True):
            node_dict = dict(data)
            nodes.append(node_dict)

        edges = []
        for source_id, target_id, data in self.graph.edges(data=True):
            edge_dict = {
                "source": source_id,
                "target": target_id,
                **data,
            }
            edges.append(edge_dict)

        return {
            "name": self.name,
            "nodes": nodes,
            "edges": edges,
            "statistics": self.get_statistics(),
        }

    def to_json(self, output_file: Optional[str] = None, indent: int = 2) -> str:
        """
        Export the CPG to JSON format.

        Args:
            output_file: Optional file path to write JSON
            indent: Indentation level for JSON

        Returns:
            JSON string
        """
        cpg_dict = self.to_dict()
        json_str = json.dumps(cpg_dict, indent=indent)

        if output_file:
            Path(output_file).write_text(json_str)

        return json_str

    def get_all_nodes(self) -> List[Dict[str, Any]]:
        """
        Get all nodes in the graph.

        Returns:
            List of node dictionaries with 'id' and properties
        """
        nodes = []
        for node_id, data in self.graph.nodes(data=True):
            node_dict = {"id": node_id}
            node_dict.update(data)
            nodes.append(node_dict)
        return nodes

    def get_all_edges(self) -> List[Dict[str, Any]]:
        """
        Get all edges in the graph.

        Returns:
            List of edge dictionaries with 'source', 'target', and properties
        """
        edges = []
        for source, target, data in self.graph.edges(data=True):
            edge_dict = {"source": source, "target": target}
            edge_dict.update(data)
            edges.append(edge_dict)
        return edges

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get statistics about the CPG.

        Returns:
            Dictionary of statistics
        """
        # Count nodes by type
        node_types = {}
        for _, data in self.graph.nodes(data=True):
            node_type = data.get(NodeProperty.TYPE, "unknown")
            node_types[node_type] = node_types.get(node_type, 0) + 1

        # Count edges by type
        edge_types = {}
        for _, _, data in self.graph.edges(data=True):
            edge_type = data.get(EdgeProperty.TYPE, "unknown")
            edge_types[edge_type] = edge_types.get(edge_type, 0) + 1

        return {
            "total_nodes": self.graph.number_of_nodes(),
            "total_edges": self.graph.number_of_edges(),
            "node_types": node_types,
            "edge_types": edge_types,
            "files": len(self._file_nodes),
            "functions": len(self._function_nodes),
            "modules": len(self._module_nodes),
        }

    def __len__(self) -> int:
        """Return the number of nodes in the CPG."""
        return self.graph.number_of_nodes()

    def __repr__(self) -> str:
        """String representation for debugging."""
        stats = self.get_statistics()
        return (
            f"CodePropertyGraph(name='{self.name}', "
            f"nodes={stats['total_nodes']}, edges={stats['total_edges']})"
        )


def build_cpg(directory: str, **kwargs) -> CodePropertyGraph:
    """
    Build a Code Property Graph from a directory of source code.

    Args:
        directory: Path to the directory containing source code
        **kwargs: Additional options

    Returns:
        The constructed Code Property Graph

    Note:
        This is a placeholder. The actual implementation is in cpg_generator.py
    """
    from property_graph_engine.cpg.cpg_generator import CPGGenerator

    generator = CPGGenerator()
    return generator.generate(directory, **kwargs)
