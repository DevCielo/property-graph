"""
Tests for the REST API.

These tests require fastapi and httpx to be installed.
Install with: pip install 'property-graph-engine[api]'
"""

import tempfile
from pathlib import Path

import pytest

# Try to import API dependencies
try:
    from fastapi.testclient import TestClient

    from property_graph_engine.api.server import create_app
    from property_graph_engine.system import CPGSystem

    API_AVAILABLE = True
except ImportError:
    API_AVAILABLE = False


@pytest.mark.skipif(not API_AVAILABLE, reason="API dependencies not installed")
class TestAPIEndpoints:
    """Test suite for REST API endpoints."""

    @pytest.fixture
    def temp_db(self):
        """Create a temporary database."""
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        yield tmp.name
        Path(tmp.name).unlink(missing_ok=True)

    @pytest.fixture
    def sample_code_dir(self, tmp_path):
        """Create sample code directory."""
        code_dir = tmp_path / "api_test"
        code_dir.mkdir()

        (code_dir / "main.py").write_text(
            """
def main():
    result = process()
    return result

def process():
    return 42
"""
        )

        return str(code_dir)

    @pytest.fixture
    def client(self, temp_db, sample_code_dir):
        """Create test client with ingested data."""
        # Ingest data first
        system = CPGSystem(temp_db)
        system.ingest(directory=sample_code_dir, languages=["python"], verbose=False)

        # Create API app
        app = create_app(db_path=temp_db)
        return TestClient(app)

    def test_health_check(self, client):
        """Test health check endpoint."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "database" in data

    def test_structural_query(self, client):
        """Test structural query endpoint."""
        response = client.post("/api/query", json={"query": "MATCH (f:Function)"})

        assert response.status_code == 200
        data = response.json()
        assert data["success"]
        assert data["count"] > 0
        assert isinstance(data["results"], list)
        assert "query_time" in data

    def test_query_with_filter(self, client):
        """Test query with name filter."""
        response = client.post(
            "/api/query", json={"query": 'MATCH (f:Function WHERE name = "main")'}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"]
        assert data["count"] >= 1

    def test_invalid_query(self, client):
        """Test invalid query handling."""
        response = client.post("/api/query", json={"query": "INVALID QUERY"})

        assert response.status_code == 200  # API returns 200 with error in response
        data = response.json()
        assert not data["success"]
        assert "error" in data

    def test_statistics_endpoint(self, client):
        """Test statistics endpoint."""
        response = client.get("/api/stats")

        assert response.status_code == 200
        data = response.json()
        assert "database" in data
        assert "queries" in data
        assert "ingestion" in data
        assert "cache" in data

        # Database should have nodes
        assert data["database"]["total_nodes"] > 0

    def test_reset_metrics(self, client):
        """Test metrics reset endpoint."""
        # Execute some queries first
        client.post("/api/query", json={"query": "MATCH (f:Function)"})
        client.post("/api/query", json={"query": "MATCH (f:Function)"})

        # Check stats
        response = client.get("/api/stats")
        stats_before = response.json()
        assert stats_before["queries"]["total_executed"] > 0

        # Reset
        response = client.post("/api/reset-metrics")
        assert response.status_code == 200
        assert response.json()["success"]

        # Check stats again
        response = client.get("/api/stats")
        stats_after = response.json()
        assert stats_after["queries"]["total_executed"] == 0

    def test_process_time_header(self, client):
        """Test that process time is included in headers."""
        response = client.post("/api/query", json={"query": "MATCH (f:Function)"})

        assert "X-Process-Time" in response.headers
        process_time = float(response.headers["X-Process-Time"])
        assert process_time > 0

    def test_semantic_search_disabled(self, temp_db, sample_code_dir):
        """Test semantic search when disabled."""
        # Create app without semantic search
        system = CPGSystem(temp_db)
        system.ingest(directory=sample_code_dir, languages=["python"], verbose=False)

        app = create_app(db_path=temp_db, enable_semantic_search=False)
        client = TestClient(app)

        # Try semantic search
        response = client.post(
            "/api/search", json={"code_snippet": "function that processes data"}
        )

        assert response.status_code == 501  # Not Implemented

    def test_cors_headers(self, client):
        """Test CORS headers are present."""
        response = client.options("/api/query")
        # CORS headers should be present
        assert "access-control-allow-origin" in response.headers

    def test_api_documentation(self, client):
        """Test that API documentation is available."""
        response = client.get("/docs")
        assert response.status_code == 200

        response = client.get("/openapi.json")
        assert response.status_code == 200
        openapi = response.json()
        assert "paths" in openapi
        assert "/api/query" in openapi["paths"]
        assert "/api/search" in openapi["paths"]
        assert "/api/stats" in openapi["paths"]


@pytest.mark.skipif(not API_AVAILABLE, reason="API dependencies not installed")
class TestAPIPerformance:
    """Performance tests for the API."""

    @pytest.fixture
    def temp_db(self):
        """Create a temporary database."""
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        yield tmp.name
        Path(tmp.name).unlink(missing_ok=True)

    @pytest.fixture
    def sample_code_dir(self, tmp_path):
        """Create sample code directory."""
        code_dir = tmp_path / "perf_test"
        code_dir.mkdir()

        # Create multiple files for better testing
        for i in range(5):
            (code_dir / f"module_{i}.py").write_text(
                f"""
def func_{i}_a():
    return func_{i}_b()

def func_{i}_b():
    return {i}
"""
            )

        return str(code_dir)

    @pytest.fixture
    def client(self, temp_db, sample_code_dir):
        """Create test client."""
        system = CPGSystem(temp_db)
        system.ingest(directory=sample_code_dir, languages=["python"], verbose=False)

        app = create_app(db_path=temp_db)
        return TestClient(app)

    def test_query_latency(self, client, benchmark):
        """Benchmark query latency."""

        def query():
            response = client.post("/api/query", json={"query": "MATCH (f:Function)"})
            assert response.status_code == 200
            return response.json()

        result = benchmark(query)
        assert result["success"]

        # Should meet performance target (<500ms)
        # Note: benchmark.stats.mean gives mean time in seconds
        # The query_time in result is just for the query execution,
        # not the full API overhead

    def test_concurrent_queries(self, client):
        """Test multiple concurrent queries."""
        import concurrent.futures

        def execute_query():
            response = client.post("/api/query", json={"query": "MATCH (f:Function)"})
            return response.json()

        # Execute 10 concurrent queries
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(execute_query) for _ in range(10)]
            results = [f.result() for f in concurrent.futures.as_completed(futures)]

        # All should succeed
        assert all(r["success"] for r in results)
        assert len(results) == 10


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
