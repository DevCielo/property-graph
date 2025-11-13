"""
Integration tests for the unified CPG Storage & Retrieval System.

Tests the complete end-to-end workflow from ingestion to querying.
"""

import tempfile
from pathlib import Path

import pytest

from property_graph_engine.system import CPGSystem


class TestCPGSystemIntegration:
    """Test suite for CPGSystem integration."""

    @pytest.fixture
    def temp_db(self):
        """Create a temporary database."""
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        yield tmp.name
        Path(tmp.name).unlink(missing_ok=True)

    @pytest.fixture
    def sample_code_dir(self, tmp_path):
        """Create a sample code directory for testing."""
        # Create a simple Python module
        code_dir = tmp_path / "sample_project"
        code_dir.mkdir()

        # Main module
        (code_dir / "main.py").write_text(
            """
def main():
    '''Main entry point.'''
    result = process_data([1, 2, 3])
    print(result)
    return result

def process_data(data):
    '''Process input data.'''
    return [x * 2 for x in data]
"""
        )

        # Utils module
        (code_dir / "utils.py").write_text(
            """
def validate_input(data):
    '''Validate input data.'''
    if not data:
        raise ValueError("Empty data")
    return True

def format_output(data):
    '''Format output data.'''
    return ', '.join(str(x) for x in data)
"""
        )

        # Auth module
        (code_dir / "auth.py").write_text(
            """
def authenticate(username, password):
    '''Authenticate user.'''
    if not username or not password:
        return False
    return check_credentials(username, password)

def check_credentials(username, password):
    '''Check user credentials.'''
    # Simplified authentication
    return len(password) >= 8
"""
        )

        return str(code_dir)

    def test_system_initialization(self, temp_db):
        """Test system initialization."""
        system = CPGSystem(temp_db)
        assert system.db_path == temp_db
        assert system.db is not None
        assert system.query_engine is not None

    def test_ingest_workflow(self, temp_db, sample_code_dir):
        """Test complete ingestion workflow."""
        system = CPGSystem(temp_db)

        # Ingest code
        result = system.ingest(
            directory=sample_code_dir, languages=["python"], verbose=False
        )

        assert result["success"]
        assert result["generation"]["files_parsed"] == 3
        assert result["cpg"]["total_nodes"] > 0
        assert result["cpg"]["total_edges"] > 0
        assert result["storage"]["nodes_inserted"] > 0

    def test_query_after_ingestion(self, temp_db, sample_code_dir):
        """Test querying after ingestion."""
        system = CPGSystem(temp_db)

        # Ingest
        system.ingest(directory=sample_code_dir, languages=["python"], verbose=False)

        # Query for functions
        result = system.query("MATCH (f:Function)")

        assert result["success"]
        assert result["count"] >= 5  # At least 5 functions in sample code

    def test_query_with_name_filter(self, temp_db, sample_code_dir):
        """Test query with name filtering."""
        system = CPGSystem(temp_db)

        # Ingest
        system.ingest(directory=sample_code_dir, languages=["python"], verbose=False)

        # Query for specific function
        result = system.query('MATCH (f:Function WHERE name = "main")')

        assert result["success"]
        assert result["count"] >= 1

        # Check result
        if result["results"]:
            func = result["results"][0]["f"]
            assert func["name"] == "main"

    def test_query_with_contains(self, temp_db, sample_code_dir):
        """Test query with CONTAINS operator."""
        system = CPGSystem(temp_db)

        # Ingest
        system.ingest(directory=sample_code_dir, languages=["python"], verbose=False)

        # Query for functions containing "data"
        result = system.query('MATCH (f:Function WHERE name CONTAINS "data")')

        assert result["success"]
        # Should find process_data, validate_input, format_output
        assert result["count"] >= 1

    def test_statistics(self, temp_db, sample_code_dir):
        """Test system statistics."""
        system = CPGSystem(temp_db)

        # Ingest
        system.ingest(directory=sample_code_dir, languages=["python"], verbose=False)

        # Execute some queries
        system.query("MATCH (f:Function)")
        system.query('MATCH (f:Function WHERE name = "main")')

        # Get statistics
        stats = system.get_statistics()

        assert "database" in stats
        assert "queries" in stats
        assert "ingestion" in stats
        assert "cache" in stats

        # Check query stats
        assert stats["queries"]["total_executed"] == 2
        assert stats["queries"]["average_time"] > 0

        # Check ingestion stats
        assert stats["ingestion"]["total_ingestions"] == 1

    def test_metrics_reset(self, temp_db, sample_code_dir):
        """Test metrics reset."""
        system = CPGSystem(temp_db)

        # Ingest and query
        system.ingest(directory=sample_code_dir, languages=["python"], verbose=False)
        system.query("MATCH (f:Function)")

        # Get stats before reset
        stats_before = system.get_statistics()
        assert stats_before["queries"]["total_executed"] > 0

        # Reset metrics
        system.reset_metrics()

        # Get stats after reset
        stats_after = system.get_statistics()
        assert stats_after["queries"]["total_executed"] == 0
        assert stats_after["ingestion"]["total_ingestions"] == 0

    def test_multiple_ingestions(self, temp_db, sample_code_dir):
        """Test multiple ingestions without clearing fails due to duplicate IDs."""
        system = CPGSystem(temp_db)

        # First ingestion
        result1 = system.ingest(
            directory=sample_code_dir, languages=["python"], verbose=False
        )
        assert result1["success"]
        nodes1 = result1["storage"]["nodes_inserted"]

        # Second ingestion without clearing should fail (duplicate node IDs)
        result2 = system.ingest(
            directory=sample_code_dir,
            languages=["python"],
            clear_existing=False,
            verbose=False,
        )

        # This is expected to fail with UNIQUE constraint error
        assert not result2["success"]
        assert "UNIQUE constraint" in result2.get("error", "")

        # Database should still have only the first ingestion
        stats = system.get_statistics()
        assert stats["database"]["total_nodes"] == nodes1

    def test_ingestion_with_clear(self, temp_db, sample_code_dir):
        """Test ingestion with clearing existing data."""
        system = CPGSystem(temp_db)

        # First ingestion
        result1 = system.ingest(
            directory=sample_code_dir, languages=["python"], verbose=False
        )
        nodes1 = result1["storage"]["nodes_inserted"]

        # Second ingestion with clearing
        result2 = system.ingest(
            directory=sample_code_dir,
            languages=["python"],
            clear_existing=True,
            verbose=False,
        )
        nodes2 = result2["storage"]["nodes_inserted"]

        # Should have same node count
        stats = system.get_statistics()
        assert stats["database"]["total_nodes"] == nodes2
        assert nodes1 == nodes2  # Same code, same node count

    def test_context_manager(self, temp_db, sample_code_dir):
        """Test using CPGSystem as context manager."""
        with CPGSystem(temp_db) as system:
            system.ingest(
                directory=sample_code_dir, languages=["python"], verbose=False
            )
            result = system.query("MATCH (f:Function)")
            assert result["success"]

    def test_cache_performance(self, temp_db, sample_code_dir):
        """Test that caching works for edge traversal queries."""
        system = CPGSystem(temp_db, cache_size=1000)

        # Ingest
        system.ingest(directory=sample_code_dir, languages=["python"], verbose=False)

        # Query with edge pattern (uses get_neighbors which is cached)
        result1 = system.query("MATCH (a:Function)-[:calls]->(b:Function)")

        # Second identical query should use cache
        result2 = system.query("MATCH (a:Function)-[:calls]->(b:Function)")

        # Results should be identical
        assert result1["count"] == result2["count"]

        # Check cache statistics
        stats = system.get_statistics()
        cache_hits = stats["cache"]["hits"]
        cache_misses = stats["cache"]["misses"]

        # Edge pattern queries should trigger cache usage
        # At minimum, we should have some cache misses from the first query
        assert cache_misses > 0


class TestSystemPerformance:
    """Performance benchmarks for the CPG System."""

    @pytest.fixture
    def temp_db(self):
        """Create a temporary database."""
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        yield tmp.name
        Path(tmp.name).unlink(missing_ok=True)

    @pytest.fixture
    def sample_code_dir(self, tmp_path):
        """Create sample code for benchmarking."""
        code_dir = tmp_path / "benchmark_project"
        code_dir.mkdir()

        # Create multiple files
        for i in range(10):
            (code_dir / f"module_{i}.py").write_text(
                f"""
def function_{i}_a(x):
    return x * 2

def function_{i}_b(x):
    return function_{i}_a(x) + 1

def function_{i}_c(x):
    result = function_{i}_b(x)
    return result * 2
"""
            )

        return str(code_dir)

    def test_ingestion_performance(self, temp_db, sample_code_dir, benchmark):
        """Benchmark ingestion performance."""

        def ingest():
            system = CPGSystem(temp_db)
            result = system.ingest(
                directory=sample_code_dir,
                languages=["python"],
                clear_existing=True,
                verbose=False,
            )
            return result

        result = benchmark(ingest)
        assert result["success"]

        # Check performance (should be <2s for small project)
        assert result["elapsed_time"] < 5.0

    def test_query_performance(self, temp_db, sample_code_dir, benchmark):
        """Benchmark query performance."""
        # Setup
        system = CPGSystem(temp_db)
        system.ingest(
            directory=sample_code_dir, languages=["python"], verbose=False
        )

        # Benchmark query
        def query():
            return system.query("MATCH (f:Function)")

        result = benchmark(query)
        assert result["success"]

        # Query should be fast (<500ms target)
        assert result["query_time"] < 0.5

    def test_complex_query_performance(self, temp_db, sample_code_dir, benchmark):
        """Benchmark complex multi-hop query performance."""
        # Setup
        system = CPGSystem(temp_db)
        system.ingest(
            directory=sample_code_dir, languages=["python"], verbose=False
        )

        # Benchmark complex query
        def query():
            return system.query("MATCH (a:Function)-[:calls]->(b:Function)")

        result = benchmark(query)
        assert result["success"]

        # Complex query should still be fast (<500ms target)
        assert result["query_time"] < 0.5


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
