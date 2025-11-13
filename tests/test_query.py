"""
Tests for query engine.
"""

import tempfile
from pathlib import Path

import pytest

from property_graph_engine.cpg import build_cpg
from property_graph_engine.cpg.code_property_graph import CodePropertyGraph
from property_graph_engine.cpg.cpg_schema import CPGEdgeType, CPGNodeType, NodeProperty
from property_graph_engine.query import QueryEngine
from property_graph_engine.query.query_parser import QueryParser
from property_graph_engine.storage import GraphDB


class TestQueryParser:
    """Tests for query parser."""

    def test_parse_simple_match(self):
        """Test parsing a simple MATCH query."""
        parser = QueryParser()
        query = 'MATCH (f:Function WHERE name = "main")'

        result = parser.parse(query)

        assert result.patterns is not None
        assert len(result.patterns) == 1

        node_a, edge, node_b = result.patterns[0]
        assert node_a.variable == "f"
        assert node_a.node_type == "Function"
        assert "name" in node_a.properties
        assert node_a.properties["name"]["value"] == "main"

    def test_parse_match_with_contains(self):
        """Test parsing MATCH with CONTAINS operator."""
        parser = QueryParser()
        query = 'MATCH (f:Function WHERE name CONTAINS "test")'

        result = parser.parse(query)

        node_a = result.patterns[0][0]
        assert node_a.properties["name"]["operator"] == "contains"
        assert node_a.properties["name"]["value"] == "test"

    def test_parse_match_with_edge(self):
        """Test parsing MATCH with edge pattern."""
        parser = QueryParser()
        query = 'MATCH (a:Function)-[:calls]->(b:Function)'

        result = parser.parse(query)

        assert len(result.patterns) == 1
        node_a, edge, node_b = result.patterns[0]

        assert node_a.variable == "a"
        assert node_a.node_type == "Function"

        assert edge is not None
        assert edge.edge_type == "calls"
        assert edge.direction == "out"

        assert node_b.variable == "b"
        assert node_b.node_type == "Function"

    def test_parse_path_query(self):
        """Test parsing FIND PATH query."""
        parser = QueryParser()
        query = 'FIND PATH FROM (a:Function name="main") TO (b:Function name="query")'

        result = parser.parse(query)

        assert result.from_pattern.variable == "a"
        assert result.from_pattern.node_type == "Function"

        assert result.to_pattern.variable == "b"
        assert result.to_pattern.node_type == "Function"

    def test_parse_path_with_max_hops(self):
        """Test parsing path query with MAX HOPS."""
        parser = QueryParser()
        query = 'FIND PATH FROM (a) TO (b) MAX HOPS 5'

        result = parser.parse(query)

        assert result.max_hops == 5

    def test_invalid_query(self):
        """Test parsing invalid query raises error."""
        parser = QueryParser()

        with pytest.raises(ValueError):
            parser.parse("INVALID QUERY")


class TestQueryExecutorWithoutDB:
    """Tests for query executor logic."""

    pass  # Most executor tests require a database


class TestQueryEngine:
    """Integration tests for query engine."""

    def setup_test_db(self):
        """Create a test database with sample data."""
        # Create temporary database
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        db = GraphDB(tmp.name)

        # Create simple CPG
        cpg = CodePropertyGraph()

        # Create main function
        main_func = cpg.add_node(
            CPGNodeType.FUNCTION,
            {
                NodeProperty.NAME: "main",
                NodeProperty.FILE_PATH: "/src/main.py",
            },
        )

        # Create helper function
        helper_func = cpg.add_node(
            CPGNodeType.FUNCTION,
            {
                NodeProperty.NAME: "helper",
                NodeProperty.FILE_PATH: "/src/utils.py",
            },
        )

        # Create test function
        test_func = cpg.add_node(
            CPGNodeType.FUNCTION,
            {
                NodeProperty.NAME: "test_main",
                NodeProperty.FILE_PATH: "/tests/test_main.py",
            },
        )

        # Create process function
        process_func = cpg.add_node(
            CPGNodeType.FUNCTION,
            {
                NodeProperty.NAME: "process",
                NodeProperty.FILE_PATH: "/src/processor.py",
            },
        )

        # Add call relationships
        cpg.add_edge(main_func, helper_func, CPGEdgeType.CALLS)
        cpg.add_edge(main_func, process_func, CPGEdgeType.CALLS)
        cpg.add_edge(helper_func, process_func, CPGEdgeType.CALLS)

        # Insert into database
        db.insert_graph(cpg)

        return db, tmp.name

    def test_simple_match_query(self):
        """Test executing a simple MATCH query."""
        db, db_path = self.setup_test_db()

        try:
            engine = QueryEngine(db)
            result = engine.execute('MATCH (f:Function WHERE name = "main")')

            assert result["success"]
            assert result["type"] == "matches"
            assert result["count"] == 1

            # Check returned node
            match = result["results"][0]
            assert "f" in match
            assert match["f"]["name"] == "main"

        finally:
            Path(db_path).unlink()

    def test_match_with_contains(self):
        """Test MATCH with CONTAINS operator."""
        db, db_path = self.setup_test_db()

        try:
            engine = QueryEngine(db)
            result = engine.execute('MATCH (f:Function WHERE name CONTAINS "test")')

            assert result["success"]
            assert result["count"] >= 1

            # Should find test_main
            names = [match["f"]["name"] for match in result["results"]]
            assert "test_main" in names

        finally:
            Path(db_path).unlink()

    def test_match_with_edge_pattern(self):
        """Test MATCH with edge pattern."""
        db, db_path = self.setup_test_db()

        try:
            engine = QueryEngine(db)
            result = engine.execute(
                'MATCH (a:Function)-[:calls]->(b:Function WHERE name = "process")'
            )

            assert result["success"]
            # main and helper both call process
            assert result["count"] >= 2

        finally:
            Path(db_path).unlink()

    def test_path_query(self):
        """Test FIND PATH query."""
        db, db_path = self.setup_test_db()

        try:
            engine = QueryEngine(db)
            result = engine.execute(
                'FIND PATH FROM (a:Function name="main") TO (b:Function name="process")'
            )

            assert result["success"]
            assert result["type"] == "paths"
            assert result["count"] >= 1

            # Check path structure
            if result["results"]:
                path = result["results"][0]
                assert len(path) >= 2
                assert path[0]["name"] == "main"
                assert path[-1]["name"] == "process"

        finally:
            Path(db_path).unlink()

    def test_path_query_with_max_hops(self):
        """Test path query with hop limit."""
        db, db_path = self.setup_test_db()

        try:
            engine = QueryEngine(db)

            # 1-hop path should not find indirect paths
            result = engine.execute(
                'FIND PATH FROM (a:Function name="main") TO (b:Function name="process") MAX HOPS 1'
            )

            assert result["success"]
            # main directly calls process, so should find 1 path
            assert result["count"] >= 1

        finally:
            Path(db_path).unlink()

    def test_query_performance(self):
        """Test query execution performance."""
        db, db_path = self.setup_test_db()

        try:
            engine = QueryEngine(db)
            result = engine.execute('MATCH (f:Function WHERE name = "main")')

            assert result["success"]
            # Should complete quickly
            assert result["query_time"] < 1.0  # Less than 1 second

        finally:
            Path(db_path).unlink()

    def test_invalid_query_handling(self):
        """Test that invalid queries return proper error."""
        db, db_path = self.setup_test_db()

        try:
            engine = QueryEngine(db)
            result = engine.execute("INVALID QUERY")

            assert not result["success"]
            assert "error" in result

        finally:
            Path(db_path).unlink()

    def test_no_results_query(self):
        """Test query that matches nothing."""
        db, db_path = self.setup_test_db()

        try:
            engine = QueryEngine(db)
            result = engine.execute('MATCH (f:Function WHERE name = "nonexistent")')

            assert result["success"]
            assert result["count"] == 0
            assert len(result["results"]) == 0

        finally:
            Path(db_path).unlink()


class TestRealCPGQueries:
    """Tests with real CPG data."""

    def test_query_real_cpg(self):
        """Test querying a real CPG."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create test files
            test_file = Path(tmpdir) / "test.py"
            test_file.write_text(
                """
def main():
    data = read_data()
    result = process(data)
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
            with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as db_file:
                db = GraphDB(db_file.name)
                db.insert_graph(cpg)

                try:
                    # Create query engine
                    engine = QueryEngine(db)

                    # Test 1: Find all functions
                    result = engine.execute("MATCH (f:Function)")
                    assert result["success"]
                    assert result["count"] == 4

                    # Test 2: Find specific function
                    result = engine.execute('MATCH (f:Function WHERE name = "main")')
                    assert result["success"]
                    assert result["count"] == 1

                    # Test 3: Find functions with "data" in name
                    result = engine.execute('MATCH (f:Function WHERE name CONTAINS "data")')
                    assert result["success"]
                    assert result["count"] >= 1  # read_data

                    print(f"\nQuery test results:")
                    print(f"  Total functions: {result['count']}")
                    print(f"  Query time: {result['query_time']:.3f}s")

                finally:
                    Path(db_file.name).unlink()


# Semantic search tests - only run if dependencies available
class TestSemanticSearch:
    """Tests for semantic search (optional)."""

    @pytest.mark.skipif(
        True, reason="Semantic search dependencies not installed by default"
    )
    def test_semantic_search_disabled(self):
        """Test that semantic search can be disabled."""
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = GraphDB(tmp.name)
            engine = QueryEngine(db, enable_semantic_search=False)

            result = engine.semantic_search("function that validates input")

            assert not result["success"]
            assert "not enabled" in result["error"].lower()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
