"""
Tests for Code Property Graph (CPG) generation.
"""

import json
import tempfile
from pathlib import Path

import pytest

from property_graph_engine.cpg.code_property_graph import CodePropertyGraph, build_cpg
from property_graph_engine.cpg.cpg_generator import CPGGenerator
from property_graph_engine.cpg.cpg_schema import CPGEdgeType, CPGNodeType, NodeProperty


class TestCodePropertyGraph:
    """Tests for the CodePropertyGraph class."""

    def test_create_empty_cpg(self):
        """Test creating an empty CPG."""
        cpg = CodePropertyGraph(name="test_cpg")
        assert cpg.name == "test_cpg"
        assert len(cpg) == 0
        assert cpg.graph.number_of_nodes() == 0

    def test_add_node(self):
        """Test adding a node to the CPG."""
        cpg = CodePropertyGraph()
        node_id = cpg.add_node(
            CPGNodeType.FUNCTION,
            {NodeProperty.NAME: "test_func", NodeProperty.FILE_PATH: "test.py"},
        )

        assert node_id is not None
        assert len(cpg) == 1

        node = cpg.get_node(node_id)
        assert node is not None
        assert node[NodeProperty.NAME] == "test_func"
        assert node[NodeProperty.TYPE] == CPGNodeType.FUNCTION.value

    def test_add_edge(self):
        """Test adding an edge to the CPG."""
        cpg = CodePropertyGraph()

        # Add two nodes
        node1 = cpg.add_node(CPGNodeType.FILE, {NodeProperty.FILE_PATH: "test.py"})
        node2 = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "func"})

        # Add edge
        cpg.add_edge(node1, node2, CPGEdgeType.CONTAINS)

        # Verify edge exists
        successors = cpg.get_successors(node1)
        assert node2 in successors

    def test_get_nodes_by_type(self):
        """Test retrieving nodes by type."""
        cpg = CodePropertyGraph()

        # Add various node types
        cpg.add_node(CPGNodeType.FILE, {NodeProperty.FILE_PATH: "test.py"})
        cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "func1"})
        cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "func2"})
        cpg.add_node(CPGNodeType.CLASS, {NodeProperty.NAME: "MyClass"})

        # Get functions
        functions = cpg.get_nodes_by_type(CPGNodeType.FUNCTION)
        assert len(functions) == 2

        # Get files
        files = cpg.get_nodes_by_type(CPGNodeType.FILE)
        assert len(files) == 1

    def test_get_edges_by_type(self):
        """Test retrieving edges by type."""
        cpg = CodePropertyGraph()

        file_node = cpg.add_node(CPGNodeType.FILE, {NodeProperty.FILE_PATH: "test.py"})
        func1 = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "func1"})
        func2 = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "func2"})

        cpg.add_edge(file_node, func1, CPGEdgeType.CONTAINS)
        cpg.add_edge(file_node, func2, CPGEdgeType.CONTAINS)
        cpg.add_edge(func1, func2, CPGEdgeType.CALLS)

        # Get contains edges
        contains_edges = cpg.get_edges_by_type(CPGEdgeType.CONTAINS)
        assert len(contains_edges) == 2

        # Get call edges
        call_edges = cpg.get_edges_by_type(CPGEdgeType.CALLS)
        assert len(call_edges) == 1

    def test_query_calls(self):
        """Test querying function calls."""
        cpg = CodePropertyGraph()

        # Create functions
        caller = cpg.add_node(
            CPGNodeType.FUNCTION,
            {NodeProperty.NAME: "caller", NodeProperty.FILE_PATH: "test.py"},
        )
        callee1 = cpg.add_node(
            CPGNodeType.FUNCTION,
            {NodeProperty.NAME: "callee1", NodeProperty.FILE_PATH: "test.py"},
        )
        callee2 = cpg.add_node(
            CPGNodeType.FUNCTION,
            {NodeProperty.NAME: "callee2", NodeProperty.FILE_PATH: "test.py"},
        )

        # Add call edges
        cpg.add_edge(caller, callee1, CPGEdgeType.CALLS)
        cpg.add_edge(caller, callee2, CPGEdgeType.CALLS)

        # Query calls
        called_funcs = cpg.query_calls("test.py::caller")
        assert "callee1" in called_funcs
        assert "callee2" in called_funcs

    def test_query_called_by(self):
        """Test querying which functions call a target function."""
        cpg = CodePropertyGraph()

        # Create functions
        caller1 = cpg.add_node(
            CPGNodeType.FUNCTION,
            {NodeProperty.NAME: "caller1", NodeProperty.FILE_PATH: "test.py"},
        )
        caller2 = cpg.add_node(
            CPGNodeType.FUNCTION,
            {NodeProperty.NAME: "caller2", NodeProperty.FILE_PATH: "test.py"},
        )
        callee = cpg.add_node(
            CPGNodeType.FUNCTION,
            {NodeProperty.NAME: "target", NodeProperty.FILE_PATH: "test.py"},
        )

        # Add call edges
        cpg.add_edge(caller1, callee, CPGEdgeType.CALLS)
        cpg.add_edge(caller2, callee, CPGEdgeType.CALLS)

        # Query called by
        callers = cpg.query_called_by("test.py::target")
        assert "caller1" in callers
        assert "caller2" in callers

    def test_to_dict(self):
        """Test exporting CPG to dictionary."""
        cpg = CodePropertyGraph(name="test_cpg")

        file_node = cpg.add_node(CPGNodeType.FILE, {NodeProperty.FILE_PATH: "test.py"})
        func_node = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "test_func"})
        cpg.add_edge(file_node, func_node, CPGEdgeType.CONTAINS)

        cpg_dict = cpg.to_dict()

        assert "name" in cpg_dict
        assert cpg_dict["name"] == "test_cpg"
        assert "nodes" in cpg_dict
        assert "edges" in cpg_dict
        assert "statistics" in cpg_dict
        assert len(cpg_dict["nodes"]) == 2
        assert len(cpg_dict["edges"]) == 1

    def test_to_json(self):
        """Test exporting CPG to JSON."""
        cpg = CodePropertyGraph(name="test_cpg")

        file_node = cpg.add_node(CPGNodeType.FILE, {NodeProperty.FILE_PATH: "test.py"})
        func_node = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "test_func"})
        cpg.add_edge(file_node, func_node, CPGEdgeType.CONTAINS)

        # Export to JSON string
        json_str = cpg.to_json()
        assert isinstance(json_str, str)

        # Verify JSON is valid
        cpg_data = json.loads(json_str)
        assert cpg_data["name"] == "test_cpg"
        assert len(cpg_data["nodes"]) == 2

    def test_get_statistics(self):
        """Test CPG statistics."""
        cpg = CodePropertyGraph()

        # Add some nodes and edges
        file_node = cpg.add_node(CPGNodeType.FILE, {NodeProperty.FILE_PATH: "test.py"})
        func1 = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "func1"})
        func2 = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "func2"})

        cpg.add_edge(file_node, func1, CPGEdgeType.CONTAINS)
        cpg.add_edge(file_node, func2, CPGEdgeType.CONTAINS)
        cpg.add_edge(func1, func2, CPGEdgeType.CALLS)

        stats = cpg.get_statistics()

        assert stats["total_nodes"] == 3
        assert stats["total_edges"] == 3
        assert stats["files"] == 1
        assert "node_types" in stats
        assert "edge_types" in stats


class TestCPGGenerator:
    """Tests for the CPG generator."""

    def test_create_generator(self):
        """Test creating a CPG generator."""
        generator = CPGGenerator()
        assert generator.parser is not None
        assert generator._stats["files_scanned"] == 0

    def test_discover_files(self):
        """Test file discovery."""
        generator = CPGGenerator()

        # Use the parser directory as test data
        parser_dir = Path(__file__).parent.parent / "src" / "property_graph_engine" / "parser"

        if parser_dir.exists():
            files = generator._discover_files(
                str(parser_dir),
                languages=["python"],
                exclude_patterns=["__pycache__", "*.pyc"],
                max_file_size=1024 * 1024,
            )

            assert len(files) > 0
            assert all(f.suffix == ".py" for f in files)

    def test_generate_cpg_simple(self):
        """Test generating CPG for a simple directory."""
        # Create a temporary directory with Python files
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a simple Python file
            test_file = Path(tmpdir) / "test.py"
            test_file.write_text(
                """
def hello():
    return "world"

def main():
    result = hello()
    print(result)

class MyClass:
    def __init__(self):
        self.value = 0
"""
            )

            # Generate CPG
            generator = CPGGenerator()
            cpg = generator.generate(
                directory=tmpdir, languages=["python"], verbose=False
            )

            # Verify CPG
            assert isinstance(cpg, CodePropertyGraph)
            assert len(cpg) > 0

            stats = generator.get_statistics()
            assert stats["files_scanned"] == 1
            assert stats["files_parsed"] == 1
            assert stats["files_failed"] == 0

            # Should have found functions and classes
            functions = cpg.get_nodes_by_type(CPGNodeType.FUNCTION)
            classes = cpg.get_nodes_by_type(CPGNodeType.CLASS)
            assert len(functions) > 0
            assert len(classes) > 0

    def test_generate_cpg_multiple_files(self):
        """Test generating CPG for multiple files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create multiple Python files
            file1 = Path(tmpdir) / "module1.py"
            file1.write_text(
                """
def func1():
    return 1
"""
            )

            file2 = Path(tmpdir) / "module2.py"
            file2.write_text(
                """
def func2():
    return 2
"""
            )

            # Generate CPG
            generator = CPGGenerator()
            cpg = generator.generate(directory=tmpdir, languages=["python"])

            # Verify both files were processed
            stats = generator.get_statistics()
            assert stats["files_scanned"] == 2
            assert stats["files_parsed"] == 2

            # Verify both functions are in the CPG
            functions = cpg.get_nodes_by_type(CPGNodeType.FUNCTION)
            assert len(functions) >= 2

    def test_exclude_patterns(self):
        """Test file exclusion patterns."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create files to include and exclude
            include_file = Path(tmpdir) / "include.py"
            include_file.write_text("def func(): pass")

            exclude_file = Path(tmpdir) / "test_exclude.py"
            exclude_file.write_text("def test(): pass")

            # Generate CPG with exclusion pattern
            generator = CPGGenerator()
            cpg = generator.generate(
                directory=tmpdir,
                languages=["python"],
                exclude_patterns=["test_*"],
            )

            stats = generator.get_statistics()
            # Only the include file should be scanned
            assert stats["files_scanned"] == 1

    def test_get_statistics(self):
        """Test generator statistics."""
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "test.py"
            test_file.write_text("def func():\n    pass\n")

            generator = CPGGenerator()
            cpg = generator.generate(directory=tmpdir, languages=["python"])

            stats = generator.get_statistics()

            assert "files_scanned" in stats
            assert "files_parsed" in stats
            assert "files_failed" in stats
            assert "total_lines" in stats
            assert "parse_time" in stats
            assert "analysis_time" in stats
            assert "total_time" in stats

            assert stats["total_time"] > 0
            assert stats["parse_time"] >= 0


class TestCPGIntegration:
    """Integration tests for CPG generation."""

    def test_build_cpg_function(self):
        """Test the build_cpg convenience function."""
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "test.py"
            test_file.write_text(
                """
def fibonacci(n):
    if n <= 1:
        return n
    return fibonacci(n-1) + fibonacci(n-2)
"""
            )

            # Use the convenience function
            cpg = build_cpg(tmpdir, languages=["python"])

            assert isinstance(cpg, CodePropertyGraph)
            assert len(cpg) > 0

    def test_json_export_import(self):
        """Test exporting and importing CPG via JSON."""
        with tempfile.TemporaryDirectory() as tmpdir:
            test_file = Path(tmpdir) / "test.py"
            test_file.write_text("def func(): pass")

            # Generate and export CPG
            cpg = build_cpg(tmpdir, languages=["python"])

            json_path = Path(tmpdir) / "cpg.json"
            cpg.to_json(str(json_path))

            # Verify file exists and is valid JSON
            assert json_path.exists()

            with open(json_path) as f:
                cpg_data = json.load(f)

            assert "name" in cpg_data
            assert "nodes" in cpg_data
            assert "edges" in cpg_data
            assert len(cpg_data["nodes"]) > 0

    def test_real_codebase(self):
        """Test on the actual property-graph-engine codebase."""
        # Use the parser module as a test case
        parser_dir = (
            Path(__file__).parent.parent
            / "src"
            / "property_graph_engine"
            / "parser"
        )

        if parser_dir.exists():
            cpg = build_cpg(
                str(parser_dir),
                languages=["python"],
                exclude_patterns=["__pycache__", "*.pyc"],
            )

            assert len(cpg) > 0

            stats = cpg.get_statistics()
            assert stats["total_nodes"] > 0
            assert stats["total_edges"] > 0
            assert stats["files"] > 0
            assert stats["functions"] > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
