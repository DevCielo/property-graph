"""
Main CPG System integrating parsing, storage, and querying.

This module provides the CPGSystem class that coordinates all components
for end-to-end CPG generation, storage, and retrieval.
"""

import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from property_graph_engine.cpg.cpg_generator import CPGGenerator
from property_graph_engine.query import QueryEngine
from property_graph_engine.storage import GraphDB


class CPGSystem:
    """
    Unified CPG Storage & Retrieval System.

    This class integrates parsing, storage, and querying capabilities
    into a single system for handling enterprise-scale codebases.

    Features:
    - Automated ingestion from source directories
    - Integrated storage with monitoring
    - Structural and semantic query interfaces
    - Performance metrics and statistics

    Example:
        >>> system = CPGSystem("my_project.db")
        >>> system.ingest("/path/to/code", languages=["python"])
        >>> results = system.query('MATCH (f:Function WHERE name = "main")')
        >>> stats = system.get_statistics()
    """

    def __init__(
        self,
        db_path: str,
        enable_semantic_search: bool = False,
        cache_size: int = 10000,
    ):
        """
        Initialize the CPG System.

        Args:
            db_path: Path to the SQLite database file
            enable_semantic_search: Whether to enable semantic search capabilities
            cache_size: Size of the graph database cache
        """
        self.db_path = db_path
        self.db = GraphDB(db_path, cache_size=cache_size)
        self.query_engine = QueryEngine(
            self.db, enable_semantic_search=enable_semantic_search
        )
        self.generator = CPGGenerator()

        # Metrics tracking
        self._metrics = {
            "total_queries": 0,
            "total_query_time": 0.0,
            "ingestion_count": 0,
            "total_ingestion_time": 0.0,
        }

    def ingest(
        self,
        directory: str,
        languages: Optional[List[str]] = None,
        exclude_patterns: Optional[List[str]] = None,
        max_file_size: int = 1_000_000,
        clear_existing: bool = False,
        verbose: bool = False,
    ) -> Dict[str, Any]:
        """
        Ingest source code from a directory into the CPG database.

        This method parses the source code, generates a CPG, and stores it
        in the database.

        Args:
            directory: Path to the source code directory
            languages: List of languages to parse (e.g., ["python", "javascript"])
            exclude_patterns: Patterns to exclude (e.g., ["*.test.py", "node_modules/*"])
            max_file_size: Maximum file size to parse in bytes
            clear_existing: Whether to clear existing data before ingestion
            verbose: Whether to print verbose output

        Returns:
            Dictionary with ingestion statistics
        """
        start_time = time.time()

        if verbose:
            print(f"Ingesting code from: {directory}")
            print(f"Languages: {languages or 'auto-detect'}")
            print(f"Database: {self.db_path}")
            print()

        # Generate CPG
        try:
            cpg = self.generator.generate(
                directory=directory,
                languages=languages,
                exclude_patterns=exclude_patterns,
                max_file_size=max_file_size,
                verbose=verbose,
            )
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "elapsed_time": time.time() - start_time,
            }

        # Insert into database
        if verbose:
            print("\nInserting CPG into database...")

        try:
            db_stats = self.db.insert_graph(cpg, clear_existing=clear_existing)
        except Exception as e:
            return {
                "success": False,
                "error": f"Database insertion failed: {e}",
                "elapsed_time": time.time() - start_time,
            }

        elapsed_time = time.time() - start_time

        # Update metrics
        self._metrics["ingestion_count"] += 1
        self._metrics["total_ingestion_time"] += elapsed_time

        # Compile statistics
        gen_stats = self.generator.get_statistics()
        cpg_stats = cpg.get_statistics()

        result = {
            "success": True,
            "elapsed_time": elapsed_time,
            "generation": gen_stats,
            "cpg": cpg_stats,
            "storage": db_stats,
            "database_path": self.db_path,
        }

        if verbose:
            print(f"\n✓ Ingestion completed in {elapsed_time:.2f}s")
            print(f"  Files parsed: {gen_stats['files_parsed']}")
            print(f"  Total lines: {gen_stats['total_lines']:,}")
            print(f"  Nodes stored: {db_stats.get('nodes_inserted', 0):,}")
            print(f"  Edges stored: {db_stats.get('edges_inserted', 0):,}")

        return result

    def query(self, query_string: str) -> Dict[str, Any]:
        """
        Execute a structural query against the CPG.

        Args:
            query_string: Query in the DSL syntax

        Returns:
            Query results with metadata

        Example:
            >>> results = system.query('MATCH (f:Function WHERE name = "main")')
        """
        start_time = time.time()
        result = self.query_engine.execute(query_string)
        elapsed_time = time.time() - start_time

        # Update metrics
        self._metrics["total_queries"] += 1
        self._metrics["total_query_time"] += elapsed_time

        return result

    def semantic_search(
        self, code_snippet: str, top_k: int = 10, node_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Perform semantic code search.

        Args:
            code_snippet: Code or description to search for
            top_k: Number of results to return
            node_type: Optional node type filter

        Returns:
            Search results with similarity scores

        Example:
            >>> results = system.semantic_search("function that validates input", top_k=5)
        """
        start_time = time.time()
        result = self.query_engine.semantic_search(
            code_snippet, top_k=top_k, node_type=node_type
        )
        elapsed_time = time.time() - start_time

        # Update metrics
        self._metrics["total_queries"] += 1
        self._metrics["total_query_time"] += elapsed_time

        return result

    def hybrid_search(
        self,
        structural_query: str,
        semantic_query: str,
        top_k: int = 10,
        structural_weight: float = 0.5,
    ) -> Dict[str, Any]:
        """
        Perform hybrid search combining structural and semantic queries.

        Args:
            structural_query: Structural query in DSL syntax
            semantic_query: Semantic search query
            top_k: Number of results to return
            structural_weight: Weight for structural results (0-1)

        Returns:
            Combined search results
        """
        start_time = time.time()
        result = self.query_engine.hybrid_search(
            structural_query, semantic_query, top_k, structural_weight
        )
        elapsed_time = time.time() - start_time

        # Update metrics
        self._metrics["total_queries"] += 1
        self._metrics["total_query_time"] += elapsed_time

        return result

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get comprehensive system statistics.

        Returns:
            Dictionary containing:
            - Database statistics (node/edge counts by type)
            - Query performance metrics
            - Cache statistics
            - System metrics
        """
        # Get database statistics
        db_stats_raw = self.db.get_statistics()

        # Normalize field names for consistency
        db_stats = {
            "total_nodes": db_stats_raw.get("node_count", 0),
            "total_edges": db_stats_raw.get("edge_count", 0),
            "nodes_by_type": db_stats_raw.get("node_types", {}),
            "edges_by_type": db_stats_raw.get("edge_types", {}),
        }

        # Compile system metrics
        avg_query_time = (
            self._metrics["total_query_time"] / self._metrics["total_queries"]
            if self._metrics["total_queries"] > 0
            else 0.0
        )

        avg_ingestion_time = (
            self._metrics["total_ingestion_time"] / self._metrics["ingestion_count"]
            if self._metrics["ingestion_count"] > 0
            else 0.0
        )

        return {
            "database": db_stats,
            "queries": {
                "total_executed": self._metrics["total_queries"],
                "total_time": self._metrics["total_query_time"],
                "average_time": avg_query_time,
            },
            "ingestion": {
                "total_ingestions": self._metrics["ingestion_count"],
                "total_time": self._metrics["total_ingestion_time"],
                "average_time": avg_ingestion_time,
            },
            "cache": {
                "hits": self.db._cache_hits,
                "misses": self.db._cache_misses,
                "hit_rate": (
                    self.db._cache_hits
                    / (self.db._cache_hits + self.db._cache_misses)
                    if (self.db._cache_hits + self.db._cache_misses) > 0
                    else 0.0
                ),
            },
        }

    def reset_metrics(self):
        """Reset all performance metrics."""
        self._metrics = {
            "total_queries": 0,
            "total_query_time": 0.0,
            "ingestion_count": 0,
            "total_ingestion_time": 0.0,
        }
        self.db._cache_hits = 0
        self.db._cache_misses = 0

    def close(self):
        """Close the database connection."""
        # GraphDB uses connection pooling, no explicit close needed
        pass

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()
        return False

    def __repr__(self):
        return f"CPGSystem(db_path='{self.db_path}')"
