#!/usr/bin/env python3
"""
Benchmark script for CPG System.

Tests ingestion and query performance on real codebases.
"""

import json
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Any

from property_graph_engine.system import CPGSystem


class CPGBenchmark:
    """Benchmark harness for CPG System."""

    def __init__(self, db_path: str):
        """Initialize benchmark."""
        self.db_path = db_path
        self.system = CPGSystem(db_path, cache_size=10000)
        self.results: List[Dict[str, Any]] = []

    def benchmark_ingestion(
        self, name: str, directory: str, languages: List[str] = None
    ) -> Dict[str, Any]:
        """Benchmark code ingestion."""
        print(f"\n{'=' * 70}")
        print(f"INGESTION BENCHMARK: {name}")
        print(f"{'=' * 70}")

        result = self.system.ingest(
            directory=directory,
            languages=languages,
            clear_existing=True,
            verbose=True,
        )

        if result["success"]:
            print(f"\n✓ Ingestion completed successfully")
            print(f"  Time: {result['elapsed_time']:.2f}s")
            print(
                f"  Nodes: {result['storage']['nodes_inserted']:,} ({result['storage']['nodes_per_second']:.0f} nodes/sec)"
            )
            print(f"  Edges: {result['storage']['edges_inserted']:,}")

            # Add to results
            benchmark_result = {
                "name": name,
                "type": "ingestion",
                "success": True,
                "elapsed_time": result["elapsed_time"],
                "nodes": result["storage"]["nodes_inserted"],
                "edges": result["storage"]["edges_inserted"],
                "nodes_per_second": result["storage"]["nodes_per_second"],
                "files_parsed": result["generation"]["files_parsed"],
                "total_lines": result["generation"]["total_lines"],
            }
            self.results.append(benchmark_result)
            return benchmark_result
        else:
            print(f"\n✗ Ingestion failed: {result.get('error')}")
            return {"name": name, "type": "ingestion", "success": False}

    def benchmark_query(self, name: str, query: str, iterations: int = 10) -> Dict[str, Any]:
        """Benchmark a single query."""
        print(f"\nQuery: {name}")
        print(f"  DSL: {query}")

        # Warm-up query
        self.system.query(query)

        # Benchmark queries
        times = []
        results_count = None

        for i in range(iterations):
            result = self.system.query(query)
            if result["success"]:
                times.append(result["query_time"])
                if results_count is None:
                    results_count = result["count"]
            else:
                print(f"  ✗ Query failed: {result.get('error')}")
                return {"name": name, "type": "query", "success": False}

        avg_time = sum(times) / len(times)
        min_time = min(times)
        max_time = max(times)

        print(f"  Results: {results_count}")
        print(f"  Avg time: {avg_time*1000:.2f}ms (min: {min_time*1000:.2f}ms, max: {max_time*1000:.2f}ms)")

        # Check if meets target (<500ms)
        target_met = avg_time < 0.5
        status = "✓" if target_met else "✗"
        print(f"  {status} Target (<500ms): {target_met}")

        benchmark_result = {
            "name": name,
            "type": "query",
            "success": True,
            "query": query,
            "results_count": results_count,
            "avg_time_ms": avg_time * 1000,
            "min_time_ms": min_time * 1000,
            "max_time_ms": max_time * 1000,
            "iterations": iterations,
            "target_met": target_met,
        }
        self.results.append(benchmark_result)
        return benchmark_result

    def run_query_benchmarks(self):
        """Run standard query benchmarks."""
        print(f"\n{'=' * 70}")
        print("QUERY BENCHMARKS")
        print(f"{'=' * 70}")

        queries = [
            ("Simple node match", "MATCH (f:Function)"),
            ("Name filter", 'MATCH (f:Function WHERE name = "main")'),
            ("Contains filter", 'MATCH (f:Function WHERE name CONTAINS "test")'),
            ("Edge pattern", "MATCH (a:Function)-[:calls]->(b:Function)"),
            (
                "Complex edge pattern",
                'MATCH (a:Function)-[:calls]->(b:Function WHERE name CONTAINS "init")',
            ),
            (
                "Path query",
                'FIND PATH FROM (a:Function name="main") TO (b:Function) MAX HOPS 5',
            ),
        ]

        for name, query in queries:
            try:
                self.benchmark_query(name, query, iterations=10)
            except Exception as e:
                print(f"  ✗ Error: {e}")

    def get_system_stats(self) -> Dict[str, Any]:
        """Get system statistics."""
        stats = self.system.get_statistics()
        print(f"\n{'=' * 70}")
        print("SYSTEM STATISTICS")
        print(f"{'=' * 70}")

        db = stats["database"]
        print(f"\nDatabase:")
        print(f"  Total nodes: {db['total_nodes']:,}")
        print(f"  Total edges: {db['total_edges']:,}")

        if db.get("nodes_by_type"):
            print(f"\n  Nodes by type:")
            for node_type, count in sorted(
                db["nodes_by_type"].items(), key=lambda x: x[1], reverse=True
            ):
                print(f"    {node_type}: {count:,}")

        if db.get("edges_by_type"):
            print(f"\n  Edges by type:")
            for edge_type, count in sorted(
                db["edges_by_type"].items(), key=lambda x: x[1], reverse=True
            ):
                print(f"    {edge_type}: {count:,}")

        queries = stats["queries"]
        print(f"\nQueries:")
        print(f"  Total executed: {queries['total_executed']}")
        print(f"  Average time: {queries['average_time']*1000:.2f}ms")

        cache = stats["cache"]
        print(f"\nCache:")
        print(f"  Hit rate: {cache['hit_rate']:.1%}")
        print(f"  Hits: {cache['hits']:,}")
        print(f"  Misses: {cache['misses']:,}")

        return stats

    def save_results(self, output_path: str):
        """Save benchmark results to JSON."""
        with open(output_path, "w") as f:
            json.dump(self.results, f, indent=2)
        print(f"\n✓ Results saved to {output_path}")


def main():
    """Run benchmarks."""
    import argparse

    parser = argparse.ArgumentParser(description="CPG System Benchmarks")
    parser.add_argument("--db", default="benchmark.db", help="Database file path")
    parser.add_argument(
        "--dir", required=True, help="Directory to ingest for benchmarking"
    )
    parser.add_argument(
        "--languages", default="python", help="Comma-separated languages"
    )
    parser.add_argument(
        "--output", default="benchmark_results.json", help="Output JSON file"
    )
    parser.add_argument(
        "--skip-ingestion", action="store_true", help="Skip ingestion (use existing DB)"
    )
    parser.add_argument(
        "--skip-queries", action="store_true", help="Skip query benchmarks"
    )

    args = parser.parse_args()

    # Parse languages
    languages = [lang.strip() for lang in args.languages.split(",")]

    print("=" * 70)
    print("CPG SYSTEM BENCHMARK")
    print("=" * 70)
    print(f"\nDatabase: {args.db}")
    print(f"Directory: {args.dir}")
    print(f"Languages: {', '.join(languages)}")

    # Create benchmark
    benchmark = CPGBenchmark(args.db)

    # Run ingestion benchmark
    if not args.skip_ingestion:
        benchmark.benchmark_ingestion(
            name=Path(args.dir).name, directory=args.dir, languages=languages
        )

    # Run query benchmarks
    if not args.skip_queries:
        benchmark.run_query_benchmarks()

    # Get system stats
    stats = benchmark.get_system_stats()

    # Save results
    benchmark.save_results(args.output)

    # Summary
    print(f"\n{'=' * 70}")
    print("SUMMARY")
    print(f"{'=' * 70}")

    total_tests = len(benchmark.results)
    successful_tests = sum(1 for r in benchmark.results if r["success"])
    print(f"\nTests: {successful_tests}/{total_tests} passed")

    # Check performance targets
    query_results = [r for r in benchmark.results if r["type"] == "query"]
    if query_results:
        all_queries_fast = all(r.get("target_met", False) for r in query_results)
        print(f"Query performance target (<500ms): {'✓ PASS' if all_queries_fast else '✗ FAIL'}")

    print(f"\n✓ Benchmark complete!")


if __name__ == "__main__":
    main()
