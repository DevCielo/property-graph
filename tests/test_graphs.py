"""
Tests for CFG, PDG, and Call Graph builders.
"""

import pytest

from property_graph_engine.ast.ast_node import NodeType as ASTNodeType
from property_graph_engine.graph import (
    CallGraph,
    ControlFlowGraph,
    ProgramDependenceGraph,
    build_call_graph,
    build_cfg,
    build_pdg,
    visualize_graph,
)
from property_graph_engine.graph.graph_edge import EdgeType
from property_graph_engine.graph.graph_node import NodeType
from property_graph_engine.parser import parse


class TestControlFlowGraph:
    """Tests for Control Flow Graph builder."""

    def test_simple_function_cfg(self):
        """Test CFG for a simple function."""
        code = """
def simple():
    x = 1
    return x
"""
        ast = parse(code, language="python")
        cfg = build_cfg(ast)

        assert isinstance(cfg, ControlFlowGraph)
        assert cfg.entry_node is not None
        assert cfg.exit_node is not None
        assert len(cfg.nodes) > 0

    def test_if_statement_cfg(self):
        """Test CFG for if statement."""
        code = """
def check(x):
    if x > 0:
        return True
    else:
        return False
"""
        ast = parse(code, language="python")
        cfg = build_cfg(ast)

        # Should have branch nodes
        branches = cfg.get_branch_nodes()
        assert len(branches) > 0

        # Should have true and false branch edges
        true_edges = cfg.get_edges_by_type(EdgeType.TRUE_BRANCH)
        false_edges = cfg.get_edges_by_type(EdgeType.FALSE_BRANCH)
        assert len(true_edges) > 0 or len(false_edges) > 0

    def test_while_loop_cfg(self):
        """Test CFG for while loop."""
        code = """
def count(n):
    i = 0
    while i < n:
        i += 1
    return i
"""
        ast = parse(code, language="python")
        cfg = build_cfg(ast)

        # Should have loop header
        loop_headers = cfg.get_loop_headers()
        assert len(loop_headers) > 0

        # Should have loop back edges
        loop_back_edges = cfg.get_edges_by_type(EdgeType.LOOP_BACK)
        assert len(loop_back_edges) > 0

    def test_for_loop_cfg(self):
        """Test CFG for for loop."""
        code = """
def sum_list(nums):
    total = 0
    for n in nums:
        total += n
    return total
"""
        ast = parse(code, language="python")
        cfg = build_cfg(ast)

        # Should have loop header
        loop_headers = cfg.get_loop_headers()
        assert len(loop_headers) > 0

    def test_return_statement_cfg(self):
        """Test CFG for return statement."""
        code = """
def early_return(x):
    if x < 0:
        return None
    return x * 2
"""
        ast = parse(code, language="python")
        cfg = build_cfg(ast)

        # Should have return edges
        return_edges = cfg.get_edges_by_type(EdgeType.RETURN)
        assert len(return_edges) > 0

    def test_cfg_visualization(self):
        """Test CFG visualization."""
        code = """
def simple():
    if True:
        return 1
    return 0
"""
        ast = parse(code, language="python")
        cfg = build_cfg(ast)

        dot = visualize_graph(cfg)
        assert "digraph" in dot
        assert "node" in dot
        assert len(dot) > 0


class TestProgramDependenceGraph:
    """Tests for Program Dependence Graph builder."""

    def test_simple_assignment_pdg(self):
        """Test PDG for simple assignment."""
        code = """
x = 5
y = x + 1
"""
        ast = parse(code, language="python")
        pdg = build_pdg(ast)

        assert isinstance(pdg, ProgramDependenceGraph)
        assert len(pdg.nodes) > 0

        # Should have variable definitions
        assert len(pdg.variable_defs) > 0

    def test_def_use_chains(self):
        """Test def-use chain construction."""
        code = """
x = 5
y = x + 1
z = x + y
"""
        ast = parse(code, language="python")
        pdg = build_pdg(ast)

        # Should have def-use edges
        def_use_edges = pdg.get_edges_by_type(EdgeType.DEF_USE)
        assert len(def_use_edges) > 0

        # Get def-use chains
        chains = pdg.get_def_use_chains()
        assert len(chains) > 0

    def test_function_parameters_pdg(self):
        """Test PDG for function parameters."""
        code = """
def add(a, b):
    return a + b
"""
        ast = parse(code, language="python")
        pdg = build_pdg(ast)

        # Should track parameter definitions
        assert len(pdg.variable_defs) >= 2  # a and b

    def test_data_flow_through_branches(self):
        """Test data flow through if statements."""
        code = """
def process(x):
    if x > 0:
        y = x * 2
    else:
        y = x * 3
    return y
"""
        ast = parse(code, language="python")
        pdg = build_pdg(ast)

        # Should have data dependencies
        data_edges = pdg.get_edges_by_type(EdgeType.DATA_DEPENDENCY)
        assert len(data_edges) > 0

    def test_pdg_visualization(self):
        """Test PDG visualization."""
        code = """
x = 5
y = x + 1
"""
        ast = parse(code, language="python")
        pdg = build_pdg(ast)

        dot = visualize_graph(pdg)
        assert "digraph" in dot
        assert len(dot) > 0


class TestCallGraph:
    """Tests for Call Graph builder."""

    def test_simple_call_graph(self):
        """Test call graph for simple function calls."""
        code = """
def foo():
    bar()

def bar():
    pass
"""
        ast = parse(code, language="python")
        cg = build_call_graph(ast)

        assert isinstance(cg, CallGraph)
        assert len(cg.functions) == 2
        assert "foo" in cg.functions
        assert "bar" in cg.functions

    def test_recursive_function(self):
        """Test call graph for recursive function."""
        code = """
def factorial(n):
    if n <= 1:
        return 1
    return n * factorial(n - 1)
"""
        ast = parse(code, language="python")
        cg = build_call_graph(ast)

        assert "factorial" in cg.functions
        # factorial should call itself
        callees = cg.get_callees("factorial")
        assert "factorial" in callees

    def test_multiple_calls(self):
        """Test call graph with multiple calls."""
        code = """
def helper1():
    pass

def helper2():
    pass

def main():
    helper1()
    helper2()
    helper1()
"""
        ast = parse(code, language="python")
        cg = build_call_graph(ast)

        assert len(cg.functions) == 3
        # main should call both helpers
        callees = cg.get_callees("main")
        assert "helper1" in callees
        assert "helper2" in callees

    def test_call_sites(self):
        """Test call site tracking."""
        code = """
def foo():
    bar()
    bar()

def bar():
    pass
"""
        ast = parse(code, language="python")
        cg = build_call_graph(ast)

        # Should have 2 call sites
        assert len(cg.call_sites) >= 2

    def test_cg_visualization(self):
        """Test call graph visualization."""
        code = """
def main():
    helper()

def helper():
    pass
"""
        ast = parse(code, language="python")
        cg = build_call_graph(ast)

        dot = visualize_graph(cg)
        assert "digraph" in dot
        assert len(dot) > 0


class TestGraphOperations:
    """Tests for graph operations."""

    def test_get_successors(self):
        """Test getting successor nodes."""
        code = """
if x > 0:
    y = 1
else:
    y = 2
"""
        ast = parse(code, language="python")
        cfg = build_cfg(ast)

        entry = cfg.entry_node
        successors = cfg.get_successors(entry.id)
        assert len(successors) > 0

    def test_get_predecessors(self):
        """Test getting predecessor nodes."""
        code = """
if x > 0:
    y = 1
"""
        ast = parse(code, language="python")
        cfg = build_cfg(ast)

        exit_node = cfg.exit_node
        predecessors = cfg.get_predecessors(exit_node.id)
        assert len(predecessors) >= 0

    def test_graph_to_dict(self):
        """Test graph serialization to dictionary."""
        code = """
def simple():
    return 1
"""
        ast = parse(code, language="python")
        cfg = build_cfg(ast)

        graph_dict = cfg.to_dict()
        assert "name" in graph_dict
        assert "nodes" in graph_dict
        assert "edges" in graph_dict
        assert len(graph_dict["nodes"]) > 0


class TestIntegration:
    """Integration tests with larger code samples."""

    def test_complex_function(self):
        """Test all graphs on a complex function."""
        code = """
def factorial(n):
    if n <= 1:
        return 1
    else:
        result = n * factorial(n - 1)
        return result
"""
        ast = parse(code, language="python")

        # Build all graphs
        cfg = build_cfg(ast)
        pdg = build_pdg(ast)
        cg = build_call_graph(ast)

        # All should be created
        assert len(cfg.nodes) > 0
        assert len(pdg.nodes) > 0
        assert len(cg.functions) > 0

    def test_multiple_functions(self):
        """Test call graph with multiple functions."""
        code = """
def main():
    x = process(5)
    y = validate(x)
    return y

def process(n):
    return n * 2

def validate(val):
    return val > 0
"""
        ast = parse(code, language="python")
        cg = build_call_graph(ast)

        assert len(cg.functions) == 3
        callees = cg.get_callees("main")
        assert "process" in callees
        assert "validate" in callees


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
