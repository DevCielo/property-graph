#!/usr/bin/env python3
"""
CLI for the unified CPG Storage & Retrieval System.

Commands:
    cpg_system ingest <directory> --db <database>    - Ingest code into CPG database
    cpg_system query --db <database> --query <query> - Execute a structural query
    cpg_system search --db <database> --code <code>  - Perform semantic search
    cpg_system stats --db <database>                 - Show system statistics
    cpg_system serve --db <database>                 - Start REST API server
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from property_graph_engine.system import CPGSystem


def cmd_ingest(args):
    """Ingest source code into CPG database."""
    print(f"{'=' * 70}")
    print("CPG INGESTION")
    print(f"{'=' * 70}\n")

    # Parse exclude patterns
    exclude_patterns = None
    if args.exclude:
        exclude_patterns = [p.strip() for p in args.exclude.split(",")]

    # Parse languages
    languages = None
    if args.languages:
        languages = [lang.strip() for lang in args.languages.split(",")]

    # Create system
    system = CPGSystem(args.db, cache_size=args.cache_size)

    # Ingest
    try:
        result = system.ingest(
            directory=args.directory,
            languages=languages,
            exclude_patterns=exclude_patterns,
            max_file_size=args.max_file_size,
            clear_existing=args.clear,
            verbose=not args.quiet,
        )

        if not result["success"]:
            print(f"\n✗ Ingestion failed: {result.get('error')}", file=sys.stderr)
            return 1

        # Print summary if not already printed
        if args.quiet:
            print("\n" + "=" * 70)
            print("INGESTION SUMMARY")
            print("=" * 70)
            print(f"\nElapsed time: {result['elapsed_time']:.2f}s")
            print(f"Files parsed: {result['generation']['files_parsed']}")
            print(f"Total lines: {result['generation']['total_lines']:,}")
            print(f"Nodes stored: {result['storage'].get('nodes_inserted', 0):,}")
            print(f"Edges stored: {result['storage'].get('edges_inserted', 0):,}")

        # Save stats if requested
        if args.output:
            with open(args.output, "w") as f:
                json.dump(result, f, indent=2)
            print(f"\n✓ Stats saved to {args.output}")

        return 0

    except Exception as e:
        print(f"\n✗ Error: {e}", file=sys.stderr)
        if args.verbose:
            import traceback

            traceback.print_exc()
        return 1


def cmd_query(args):
    """Execute a structural query."""
    print(f"{'=' * 70}")
    print("STRUCTURAL QUERY")
    print(f"{'=' * 70}\n")

    # Create system
    system = CPGSystem(args.db, cache_size=args.cache_size)

    # Execute query
    try:
        result = system.query(args.query)

        print(f"Query: {args.query}")
        print(f"Success: {result['success']}")
        print(f"Results: {result['count']}")
        print(f"Query time: {result['query_time']:.4f}s\n")

        if not result["success"]:
            print(f"Error: {result.get('error')}", file=sys.stderr)
            return 1

        # Print results
        if result["results"]:
            print("=" * 70)
            print("RESULTS")
            print("=" * 70)

            for i, res in enumerate(result["results"][:args.limit], 1):
                print(f"\n[{i}]")
                if args.format == "json":
                    print(json.dumps(res, indent=2))
                else:
                    for key, value in res.items():
                        if isinstance(value, dict):
                            print(f"  {key}:")
                            for k, v in value.items():
                                if k not in ["id", "properties"]:
                                    print(f"    {k}: {v}")
                        else:
                            print(f"  {key}: {value}")

        # Save results if requested
        if args.output:
            with open(args.output, "w") as f:
                json.dump(result, f, indent=2)
            print(f"\n✓ Results saved to {args.output}")

        return 0

    except Exception as e:
        print(f"\n✗ Error: {e}", file=sys.stderr)
        if args.verbose:
            import traceback

            traceback.print_exc()
        return 1


def cmd_search(args):
    """Execute a semantic search."""
    print(f"{'=' * 70}")
    print("SEMANTIC SEARCH")
    print(f"{'=' * 70}\n")

    # Create system with semantic search enabled
    system = CPGSystem(
        args.db, enable_semantic_search=True, cache_size=args.cache_size
    )

    # Execute search
    try:
        result = system.semantic_search(
            code_snippet=args.code, top_k=args.top_k, node_type=args.node_type
        )

        print(f"Query: {args.code}")
        print(f"Success: {result['success']}")
        print(f"Results: {result['count']}\n")

        if not result["success"]:
            print(f"Error: {result.get('error')}", file=sys.stderr)
            return 1

        # Print results
        if result["results"]:
            print("=" * 70)
            print("RESULTS")
            print("=" * 70)

            for i, res in enumerate(result["results"], 1):
                node = res["node"]
                score = res["score"]
                print(f"\n[{i}] Score: {score:.4f}")
                if args.format == "json":
                    print(json.dumps(node, indent=2))
                else:
                    for key, value in node.items():
                        if key not in ["id", "properties"]:
                            print(f"  {key}: {value}")

        # Save results if requested
        if args.output:
            with open(args.output, "w") as f:
                json.dump(result, f, indent=2)
            print(f"\n✓ Results saved to {args.output}")

        return 0

    except Exception as e:
        print(f"\n✗ Error: {e}", file=sys.stderr)
        if args.verbose:
            import traceback

            traceback.print_exc()
        return 1


def cmd_stats(args):
    """Show system statistics."""
    print(f"{'=' * 70}")
    print("SYSTEM STATISTICS")
    print(f"{'=' * 70}\n")

    # Create system
    system = CPGSystem(args.db, cache_size=args.cache_size)

    # Get statistics
    try:
        stats = system.get_statistics()

        if args.format == "json":
            print(json.dumps(stats, indent=2))
        else:
            # Database stats
            db = stats["database"]
            print("DATABASE:")
            print(f"  Total nodes: {db.get('total_nodes', 0):,}")
            print(f"  Total edges: {db.get('total_edges', 0):,}")

            if "nodes_by_type" in db and db["nodes_by_type"]:
                print("\n  Nodes by type:")
                for node_type, count in sorted(
                    db["nodes_by_type"].items(), key=lambda x: x[1], reverse=True
                ):
                    print(f"    {node_type}: {count:,}")

            if "edges_by_type" in db and db["edges_by_type"]:
                print("\n  Edges by type:")
                for edge_type, count in sorted(
                    db["edges_by_type"].items(), key=lambda x: x[1], reverse=True
                ):
                    print(f"    {edge_type}: {count:,}")

            # Query stats
            queries = stats["queries"]
            print(f"\nQUERIES:")
            print(f"  Total executed: {queries['total_executed']}")
            print(f"  Total time: {queries['total_time']:.2f}s")
            print(f"  Average time: {queries['average_time']:.4f}s")

            # Ingestion stats
            ingestion = stats["ingestion"]
            print(f"\nINGESTION:")
            print(f"  Total ingestions: {ingestion['total_ingestions']}")
            print(f"  Total time: {ingestion['total_time']:.2f}s")
            print(f"  Average time: {ingestion['average_time']:.2f}s")

            # Cache stats
            cache = stats["cache"]
            print(f"\nCACHE:")
            print(f"  Hits: {cache['hits']}")
            print(f"  Misses: {cache['misses']}")
            print(f"  Hit rate: {cache['hit_rate']:.2%}")

        # Save stats if requested
        if args.output:
            with open(args.output, "w") as f:
                json.dump(stats, f, indent=2)
            print(f"\n✓ Stats saved to {args.output}")

        return 0

    except Exception as e:
        print(f"\n✗ Error: {e}", file=sys.stderr)
        if args.verbose:
            import traceback

            traceback.print_exc()
        return 1


def cmd_serve(args):
    """Start the REST API server."""
    print(f"{'=' * 70}")
    print("CPG QUERY API SERVER")
    print(f"{'=' * 70}\n")

    print(f"Database: {args.db}")
    print(f"Host: {args.host}")
    print(f"Port: {args.port}")
    print(f"Semantic search: {'enabled' if args.enable_semantic else 'disabled'}")
    print()

    try:
        from property_graph_engine.api.server import create_app

        app = create_app(
            db_path=args.db,
            enable_semantic_search=args.enable_semantic,
            cache_size=args.cache_size,
        )

        import uvicorn

        print(f"Starting server at http://{args.host}:{args.port}")
        print("API documentation available at http://{args.host}:{args.port}/docs")
        print()

        uvicorn.run(
            app,
            host=args.host,
            port=args.port,
            reload=args.reload,
            log_level="info",
        )

        return 0

    except ImportError as e:
        print(f"\n✗ Error: {e}", file=sys.stderr)
        print("Install API dependencies: pip install fastapi uvicorn", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"\n✗ Error: {e}", file=sys.stderr)
        if args.verbose:
            import traceback

            traceback.print_exc()
        return 1


def main():
    """Main entry point for the CLI."""
    parser = argparse.ArgumentParser(
        description="CPG Storage & Retrieval System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # Ingest command
    ingest_parser = subparsers.add_parser(
        "ingest", help="Ingest source code into CPG database"
    )
    ingest_parser.add_argument("directory", help="Source code directory to ingest")
    ingest_parser.add_argument("--db", required=True, help="Path to database file")
    ingest_parser.add_argument(
        "--languages", help="Comma-separated list of languages (e.g., python,javascript)"
    )
    ingest_parser.add_argument(
        "--exclude", help="Comma-separated exclude patterns (e.g., *.test.py,node_modules/*)"
    )
    ingest_parser.add_argument(
        "--max-file-size",
        type=int,
        default=1_000_000,
        help="Maximum file size in bytes (default: 1MB)",
    )
    ingest_parser.add_argument(
        "--clear", action="store_true", help="Clear existing data before ingestion"
    )
    ingest_parser.add_argument(
        "--cache-size", type=int, default=10000, help="Database cache size"
    )
    ingest_parser.add_argument("-o", "--output", help="Save stats to JSON file")
    ingest_parser.add_argument(
        "-q", "--quiet", action="store_true", help="Minimal output"
    )
    ingest_parser.add_argument(
        "-v", "--verbose", action="store_true", help="Verbose output"
    )
    ingest_parser.set_defaults(func=cmd_ingest)

    # Query command
    query_parser = subparsers.add_parser("query", help="Execute a structural query")
    query_parser.add_argument("--db", required=True, help="Path to database file")
    query_parser.add_argument(
        "--query", required=True, help="Query string in DSL syntax"
    )
    query_parser.add_argument(
        "--cache-size", type=int, default=10000, help="Database cache size"
    )
    query_parser.add_argument(
        "--limit", type=int, default=10, help="Maximum results to display"
    )
    query_parser.add_argument(
        "--format", choices=["json", "text"], default="text", help="Output format"
    )
    query_parser.add_argument("-o", "--output", help="Save results to JSON file")
    query_parser.add_argument(
        "-v", "--verbose", action="store_true", help="Verbose output"
    )
    query_parser.set_defaults(func=cmd_query)

    # Search command
    search_parser = subparsers.add_parser("search", help="Perform semantic search")
    search_parser.add_argument("--db", required=True, help="Path to database file")
    search_parser.add_argument(
        "--code", required=True, help="Code snippet or description to search for"
    )
    search_parser.add_argument(
        "--top-k", type=int, default=10, help="Number of results to return"
    )
    search_parser.add_argument("--node-type", help="Filter by node type")
    search_parser.add_argument(
        "--cache-size", type=int, default=10000, help="Database cache size"
    )
    search_parser.add_argument(
        "--format", choices=["json", "text"], default="text", help="Output format"
    )
    search_parser.add_argument("-o", "--output", help="Save results to JSON file")
    search_parser.add_argument(
        "-v", "--verbose", action="store_true", help="Verbose output"
    )
    search_parser.set_defaults(func=cmd_search)

    # Stats command
    stats_parser = subparsers.add_parser("stats", help="Show system statistics")
    stats_parser.add_argument("--db", required=True, help="Path to database file")
    stats_parser.add_argument(
        "--cache-size", type=int, default=10000, help="Database cache size"
    )
    stats_parser.add_argument(
        "--format", choices=["json", "text"], default="text", help="Output format"
    )
    stats_parser.add_argument("-o", "--output", help="Save stats to JSON file")
    stats_parser.add_argument(
        "-v", "--verbose", action="store_true", help="Verbose output"
    )
    stats_parser.set_defaults(func=cmd_stats)

    # Serve command
    serve_parser = subparsers.add_parser("serve", help="Start REST API server")
    serve_parser.add_argument("--db", required=True, help="Path to database file")
    serve_parser.add_argument(
        "--host", default="0.0.0.0", help="Host to bind to (default: 0.0.0.0)"
    )
    serve_parser.add_argument(
        "--port", type=int, default=8000, help="Port to bind to (default: 8000)"
    )
    serve_parser.add_argument(
        "--enable-semantic", action="store_true", help="Enable semantic search"
    )
    serve_parser.add_argument(
        "--cache-size", type=int, default=10000, help="Database cache size"
    )
    serve_parser.add_argument(
        "--reload", action="store_true", help="Enable auto-reload for development"
    )
    serve_parser.add_argument(
        "-v", "--verbose", action="store_true", help="Verbose output"
    )
    serve_parser.set_defaults(func=cmd_serve)

    # Parse arguments
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    # Execute command
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
