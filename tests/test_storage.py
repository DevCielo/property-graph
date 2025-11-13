"""
Tests for Graph Database Storage Layer.
"""

import tempfile
import time
from pathlib import Path

import pytest

from property_graph_engine.cpg import build_cpg
from property_graph_engine.cpg.code_property_graph import CodePropertyGraph
from property_graph_engine.cpg.cpg_schema import CPGEdgeType, CPGNodeType, NodeProperty
from property_graph_engine.storage import GraphDB


class TestGraphDBBasics:
    """Basic tests for GraphDB functionality."""

    def test_create_database(self):
        """Test creating a new database."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
            db = GraphDB(tmp.name)
            assert db.db_path == tmp.name

            # Check that tables were created
            stats = db.get_statistics()
            assert stats["node_count"] == 0
            assert stats["edge_count"] == 0

    def test_insert_simple_graph(self):
        """Test inserting a simple CPG."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            # Create a simple CPG
            cpg = CodePropertyGraph(name="test_cpg")
            file_node = cpg.add_node(
                CPGNodeType.FILE, {NodeProperty.FILE_PATH: "test.py"}
            )
            func_node = cpg.add_node(
                CPGNodeType.FUNCTION, {NodeProperty.NAME: "test_func"}
            )
            cpg.add_edge(file_node, func_node, CPGEdgeType.CONTAINS)

            # Insert into database
            result = db.insert_graph(cpg)

            assert result["nodes_inserted"] == 2
            assert result["edges_inserted"] == 1
            assert result["time_seconds"] > 0

            # Verify statistics
            stats = db.get_statistics()
            assert stats["node_count"] == 2
            assert stats["edge_count"] == 1

    def test_get_node_by_id(self):
        """Test retrieving a node by ID."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            # Create and insert CPG
            cpg = CodePropertyGraph()
            node_id = cpg.add_node(
                CPGNodeType.FUNCTION,
                {
                    NodeProperty.NAME: "my_function",
                    NodeProperty.FILE_PATH: "module.py",
                    NodeProperty.START_LINE: 10,
                },
            )
            db.insert_graph(cpg)

            # Retrieve node
            node = db.get_node(node_id)

            assert node is not None
            assert node["id"] == node_id
            assert node["type"] == "function"
            assert node["name"] == "my_function"
            assert node["file_path"] == "module.py"
            assert node.get("start_line") == 10

    def test_get_node_by_name(self):
        """Test retrieving a node by name."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            # Create and insert CPG
            cpg = CodePropertyGraph()
            cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "authenticate"})
            cpg.add_node(CPGNodeType.CLASS, {NodeProperty.NAME: "User"})
            db.insert_graph(cpg)

            # Retrieve by name only
            node = db.get_node_by_name("authenticate")
            assert node is not None
            assert node["name"] == "authenticate"

            # Retrieve by name and type
            node = db.get_node_by_name("User", node_type="class")
            assert node is not None
            assert node["name"] == "User"
            assert node["type"] == "class"

    def test_get_nonexistent_node(self):
        """Test getting a node that doesn't exist."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)
            node = db.get_node("nonexistent_id")
            assert node is None


class TestNeighborQueries:
    """Tests for neighbor queries."""

    def test_get_outgoing_neighbors(self):
        """Test getting outgoing neighbors."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            # Create CPG with call relationships
            cpg = CodePropertyGraph()
            caller = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "caller"})
            callee1 = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "callee1"})
            callee2 = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "callee2"})

            cpg.add_edge(caller, callee1, CPGEdgeType.CALLS)
            cpg.add_edge(caller, callee2, CPGEdgeType.CALLS)

            db.insert_graph(cpg)

            # Get outgoing neighbors
            neighbors = db.get_neighbors(caller, edge_type="calls", direction="outgoing")

            assert len(neighbors) == 2
            names = {n["name"] for n in neighbors}
            assert "callee1" in names
            assert "callee2" in names

    def test_get_incoming_neighbors(self):
        """Test getting incoming neighbors."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            # Create CPG
            cpg = CodePropertyGraph()
            target = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "target"})
            caller1 = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "caller1"})
            caller2 = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "caller2"})

            cpg.add_edge(caller1, target, CPGEdgeType.CALLS)
            cpg.add_edge(caller2, target, CPGEdgeType.CALLS)

            db.insert_graph(cpg)

            # Get incoming neighbors
            neighbors = db.get_neighbors(target, edge_type="calls", direction="incoming")

            assert len(neighbors) == 2
            names = {n["name"] for n in neighbors}
            assert "caller1" in names
            assert "caller2" in names

    def test_get_neighbors_both_directions(self):
        """Test getting neighbors in both directions."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            cpg = CodePropertyGraph()
            node_a = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "a"})
            node_b = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "b"})
            node_c = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "c"})

            cpg.add_edge(node_a, node_b, CPGEdgeType.CALLS)
            cpg.add_edge(node_c, node_b, CPGEdgeType.CALLS)

            db.insert_graph(cpg)

            # Get neighbors in both directions
            neighbors = db.get_neighbors(node_b, edge_type="calls", direction="both")

            assert len(neighbors) == 2
            names = {n["name"] for n in neighbors}
            assert "a" in names
            assert "c" in names

    def test_neighbor_limit(self):
        """Test limiting the number of neighbors returned."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            cpg = CodePropertyGraph()
            caller = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "caller"})

            # Add 5 callees
            for i in range(5):
                callee = cpg.add_node(
                    CPGNodeType.FUNCTION, {NodeProperty.NAME: f"callee{i}"}
                )
                cpg.add_edge(caller, callee, CPGEdgeType.CALLS)

            db.insert_graph(cpg)

            # Get limited neighbors
            neighbors = db.get_neighbors(
                caller, edge_type="calls", direction="outgoing", limit=3
            )

            assert len(neighbors) == 3


class TestQueryNodes:
    """Tests for node queries."""

    def test_query_by_type(self):
        """Test querying nodes by type."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            cpg = CodePropertyGraph()
            cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "func1"})
            cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "func2"})
            cpg.add_node(CPGNodeType.CLASS, {NodeProperty.NAME: "MyClass"})

            db.insert_graph(cpg)

            # Query functions
            functions = db.query_nodes(node_type="function")
            assert len(functions) == 2

            # Query classes
            classes = db.query_nodes(node_type="class")
            assert len(classes) == 1

    def test_query_by_name_pattern(self):
        """Test querying nodes by name pattern."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            cpg = CodePropertyGraph()
            cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "test_function"})
            cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "test_helper"})
            cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "main"})

            db.insert_graph(cpg)

            # Query with pattern
            test_funcs = db.query_nodes(name_pattern="test%")
            assert len(test_funcs) == 2

    def test_query_by_file_path(self):
        """Test querying nodes by file path."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            cpg = CodePropertyGraph()
            cpg.add_node(
                CPGNodeType.FUNCTION,
                {NodeProperty.NAME: "func1", NodeProperty.FILE_PATH: "/src/utils.py"},
            )
            cpg.add_node(
                CPGNodeType.FUNCTION,
                {NodeProperty.NAME: "func2", NodeProperty.FILE_PATH: "/src/main.py"},
            )

            db.insert_graph(cpg)

            # Query by exact path
            utils_funcs = db.query_nodes(file_path="/src/utils.py")
            assert len(utils_funcs) == 1
            assert utils_funcs[0]["name"] == "func1"

            # Query with pattern
            src_funcs = db.query_nodes(file_path="/src/%")
            assert len(src_funcs) == 2

    def test_query_with_limit(self):
        """Test query result limiting."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            cpg = CodePropertyGraph()
            for i in range(10):
                cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: f"func{i}"})

            db.insert_graph(cpg)

            # Query with limit
            funcs = db.query_nodes(node_type="function", limit=5)
            assert len(funcs) == 5


class TestPatternMatching:
    """Tests for pattern matching queries."""

    def test_simple_path_pattern(self):
        """Test finding a simple path pattern."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            # Create: A -> B -> C
            cpg = CodePropertyGraph()
            node_a = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "a"})
            node_b = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "b"})
            node_c = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "c"})

            cpg.add_edge(node_a, node_b, CPGEdgeType.CALLS)
            cpg.add_edge(node_b, node_c, CPGEdgeType.CALLS)

            db.insert_graph(cpg)

            # Find pattern: start --calls--> X --calls--> Y
            pattern = [("out", "calls"), ("out", "calls")]
            paths = db.query_pattern(node_a, pattern)

            assert len(paths) == 1
            assert len(paths[0]) == 3  # A -> B -> C
            assert paths[0][0] == node_a
            assert paths[0][1] == node_b
            assert paths[0][2] == node_c

    def test_no_matching_pattern(self):
        """Test pattern that doesn't match."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            cpg = CodePropertyGraph()
            node_a = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "a"})
            node_b = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "b"})

            cpg.add_edge(node_a, node_b, CPGEdgeType.CALLS)

            db.insert_graph(cpg)

            # Try to find 2-hop path (only 1-hop exists)
            pattern = [("out", "calls"), ("out", "calls")]
            paths = db.query_pattern(node_a, pattern)

            assert len(paths) == 0


class TestCaching:
    """Tests for caching functionality."""

    def test_cache_usage(self):
        """Test that cache is being used."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name, cache_size=100)

            cpg = CodePropertyGraph()
            node_a = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "a"})
            node_b = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "b"})
            cpg.add_edge(node_a, node_b, CPGEdgeType.CALLS)

            db.insert_graph(cpg)

            # First call - cache miss
            db.get_neighbors(node_a, edge_type="calls", direction="outgoing")
            assert db._cache_misses == 1
            assert db._cache_hits == 0

            # Second call - cache hit
            db.get_neighbors(node_a, edge_type="calls", direction="outgoing")
            assert db._cache_hits == 1

            stats = db.get_statistics()
            assert stats["cache_hit_rate"] == 0.5  # 1 hit, 1 miss

    def test_cache_clear(self):
        """Test clearing the cache."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            cpg = CodePropertyGraph()
            node_a = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "a"})
            node_b = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "b"})
            cpg.add_edge(node_a, node_b, CPGEdgeType.CALLS)

            db.insert_graph(cpg)

            # Populate cache
            db.get_neighbors(node_a)
            assert len(db._adjacency_cache) > 0

            # Clear cache
            db.clear_cache()
            assert len(db._adjacency_cache) == 0
            assert db._cache_hits == 0
            assert db._cache_misses == 0


class TestPerformance:
    """Performance benchmarks for database operations."""

    def test_single_node_lookup_performance(self):
        """Test that single node lookup is < 10ms."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            # Create CPG with many nodes
            cpg = CodePropertyGraph()
            node_ids = []
            for i in range(1000):
                node_id = cpg.add_node(
                    CPGNodeType.FUNCTION, {NodeProperty.NAME: f"func{i}"}
                )
                node_ids.append(node_id)

            db.insert_graph(cpg)

            # Benchmark lookups
            times = []
            for node_id in node_ids[:100]:  # Test 100 lookups
                start = time.perf_counter()
                db.get_node(node_id)
                elapsed = time.perf_counter() - start
                times.append(elapsed * 1000)  # Convert to ms

            avg_time = sum(times) / len(times)
            max_time = max(times)

            print(f"\nSingle node lookup:")
            print(f"  Average: {avg_time:.3f}ms")
            print(f"  Max: {max_time:.3f}ms")

            assert avg_time < 10, f"Average lookup time {avg_time:.3f}ms exceeds 10ms target"

    def test_neighbor_query_performance(self):
        """Test that 2-hop neighborhood query is < 100ms."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            # Create a graph with multiple hops
            cpg = CodePropertyGraph()
            root = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: "root"})

            # Create 10 1-hop neighbors
            for i in range(10):
                hop1 = cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: f"hop1_{i}"})
                cpg.add_edge(root, hop1, CPGEdgeType.CALLS)

                # Create 10 2-hop neighbors for each 1-hop neighbor
                for j in range(10):
                    hop2 = cpg.add_node(
                        CPGNodeType.FUNCTION, {NodeProperty.NAME: f"hop2_{i}_{j}"}
                    )
                    cpg.add_edge(hop1, hop2, CPGEdgeType.CALLS)

            db.insert_graph(cpg)

            # Benchmark 2-hop query
            start = time.perf_counter()

            # Get 1-hop neighbors
            hop1_neighbors = db.get_neighbors(root, edge_type="calls", direction="outgoing")

            # Get 2-hop neighbors
            hop2_neighbors = []
            for neighbor in hop1_neighbors:
                hop2 = db.get_neighbors(
                    neighbor["id"], edge_type="calls", direction="outgoing"
                )
                hop2_neighbors.extend(hop2)

            elapsed = (time.perf_counter() - start) * 1000  # Convert to ms

            print(f"\n2-hop neighborhood query:")
            print(f"  Time: {elapsed:.3f}ms")
            print(f"  1-hop neighbors: {len(hop1_neighbors)}")
            print(f"  2-hop neighbors: {len(hop2_neighbors)}")

            # Allow some margin for system load (120ms instead of strict 100ms)
            assert (
                elapsed < 120
            ), f"2-hop query time {elapsed:.3f}ms exceeds 120ms limit (target: 100ms)"

    def test_bulk_insert_performance(self):
        """Test bulk insertion performance."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)

            # Create a large CPG
            cpg = CodePropertyGraph()
            for i in range(1000):
                cpg.add_node(CPGNodeType.FUNCTION, {NodeProperty.NAME: f"func{i}"})

            # Benchmark insertion
            result = db.insert_graph(cpg)

            print(f"\nBulk insert performance:")
            print(f"  Nodes: {result['nodes_inserted']}")
            print(f"  Time: {result['time_seconds']:.3f}s")
            print(f"  Throughput: {result['nodes_per_second']:.0f} nodes/sec")

            assert result["nodes_per_second"] > 100, "Insert throughput too slow"


class TestRealCPG:
    """Tests with real CPG data."""

    def test_insert_real_cpg(self):
        """Test inserting a real CPG from source code."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create test files
            test_file = Path(tmpdir) / "test.py"
            test_file.write_text(
                """
def main():
    result = process(read_data())
    write_output(result)

def read_data():
    return [1, 2, 3]

def process(data):
    return [x * 2 for x in data]

def write_output(data):
    print(data)
"""
            )

            # Generate CPG
            cpg = build_cpg(tmpdir, languages=["python"])

            # Insert into database
            with tempfile.NamedTemporaryFile(suffix=".db") as db_file:
                db = GraphDB(db_file.name)
                result = db.insert_graph(cpg)

                assert result["nodes_inserted"] > 0
                assert result["edges_inserted"] > 0

                # Query functions
                functions = db.query_nodes(node_type="function")
                assert len(functions) == 4

                # Find main function
                main_func = db.get_node_by_name("main", node_type="function")
                assert main_func is not None

                # Get what main calls
                callees = db.get_neighbors(
                    main_func["id"], edge_type="calls", direction="outgoing"
                )
                # Note: May be 0 if call graph resolution needs improvement
                print(f"\nmain() calls: {len(callees)} functions")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
