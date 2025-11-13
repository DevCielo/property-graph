#!/usr/bin/env python3
"""
CLI tool for Code Property Graph generation and querying.

Usage:
    cpg-generator generate <directory> [options]
    cpg-generator query <cpg_file> [options]
    cpg-generator stats <cpg_file>
"""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Optional

from property_graph_engine.cpg.cpg_generator import CPGGenerator
from property_graph_engine.cpg.code_property_graph import CodePropertyGraph


def cmd_generate(args):
    """Generate a CPG from a source directory."""
    print(f"Generating CPG for directory: {args.directory}")
    print(f"Languages: {', '.join(args.languages)}")
    print(f"Output: {args.output}")
    print()

    # Create generator
    generator = CPGGenerator()

    # Parse exclude patterns
    exclude_patterns = []
    if args.exclude:
        exclude_patterns = [p.strip() for p in args.exclude.split(",")]

    # Generate CPG
    start_time = time.time()
    try:
        cpg = generator.generate(
            directory=args.directory,
            languages=args.languages,
            exclude_patterns=exclude_patterns if exclude_patterns else None,
            max_file_size=args.max_file_size,
            verbose=args.verbose,
        )
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Error generating CPG: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1

    elapsed = time.time() - start_time

    # Save to file
    if args.output:
        print(f"\nSaving CPG to {args.output}...")
        try:
            cpg.to_json(args.output)
            print(f"✓ CPG saved successfully")
        except Exception as e:
            print(f"Error saving CPG: {e}", file=sys.stderr)
            return 1

    # Print summary
    stats = generator.get_statistics()
    cpg_stats = cpg.get_statistics()

    print(f"\n{'=' * 70}")
    print("GENERATION SUMMARY")
    print('=' * 70)
    print(f"\nFiles:")
    print(f"  Scanned:  {stats['files_scanned']}")
    print(f"  Parsed:   {stats['files_parsed']}")
    print(f"  Failed:   {stats['files_failed']}")
    print(f"  Lines:    {stats['total_lines']:,}")

    print(f"\nGraph:")
    print(f"  Nodes:     {cpg_stats['total_nodes']:,}")
    print(f"  Edges:     {cpg_stats['total_edges']:,}")
    print(f"  Files:     {cpg_stats['files']}")
    print(f"  Functions: {cpg_stats['functions']}")
    print(f"  Modules:   {cpg_stats['modules']}")

    print(f"\nPerformance:")
    print(f"  Total Time:   {elapsed:.2f}s")
    if stats['total_lines'] > 0:
        loc_per_sec = stats['total_lines'] / elapsed
        print(f"  Throughput:   {loc_per_sec:,.0f} LOC/sec")

    print(f"\n✓ CPG generation completed successfully")
    return 0


def cmd_query(args):
    """Query a CPG file."""
    # Load CPG from JSON
    print(f"Loading CPG from {args.cpg_file}...")

    try:
        with open(args.cpg_file, 'r') as f:
            cpg_data = json.load(f)
    except FileNotFoundError:
        print(f"Error: CPG file not found: {args.cpg_file}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON in CPG file: {e}", file=sys.stderr)
        return 1

    # Reconstruct CPG (simplified - would need a from_dict method)
    print(f"CPG loaded: {cpg_data['name']}")
    print(f"  Nodes: {cpg_data['statistics']['total_nodes']:,}")
    print(f"  Edges: {cpg_data['statistics']['total_edges']:,}")

    # Handle different query types
    if args.function:
        print(f"\nQuerying function: {args.function}")

        # Find function node
        func_nodes = [n for n in cpg_data['nodes']
                      if n.get('name') == args.function and
                      n.get('type') in ('function', 'method')]

        if not func_nodes:
            print(f"  Function '{args.function}' not found")
            return 1

        func_node = func_nodes[0]
        print(f"\nFunction Details:")
        print(f"  Name:      {func_node.get('name')}")
        print(f"  Type:      {func_node.get('type')}")
        print(f"  File:      {func_node.get('file_path', 'N/A')}")
        print(f"  Async:     {func_node.get('is_async', False)}")

        params = func_node.get('parameters', [])
        if params:
            print(f"  Parameters: {', '.join(params)}")

        if args.show_calls:
            # Find outgoing call edges
            func_id = func_node['id']
            call_edges = [e for e in cpg_data['edges']
                          if e['source'] == func_id and e.get('type') == 'calls']

            if call_edges:
                print(f"\n  Calls ({len(call_edges)}):")
                for edge in call_edges:
                    target_node = next((n for n in cpg_data['nodes']
                                       if n['id'] == edge['target']), None)
                    if target_node:
                        print(f"    - {target_node.get('name', 'unknown')}")
            else:
                print(f"\n  No outgoing calls")

        if args.show_called_by:
            # Find incoming call edges
            func_id = func_node['id']
            caller_edges = [e for e in cpg_data['edges']
                           if e['target'] == func_id and e.get('type') == 'calls']

            if caller_edges:
                print(f"\n  Called by ({len(caller_edges)}):")
                for edge in caller_edges:
                    source_node = next((n for n in cpg_data['nodes']
                                       if n['id'] == edge['source']), None)
                    if source_node:
                        print(f"    - {source_node.get('name', 'unknown')}")
            else:
                print(f"\n  Not called by any tracked functions")

    elif args.file:
        print(f"\nQuerying file: {args.file}")

        # Find file node
        file_nodes = [n for n in cpg_data['nodes']
                      if n.get('type') == 'file' and args.file in n.get('file_path', '')]

        if not file_nodes:
            print(f"  File not found")
            return 1

        file_node = file_nodes[0]
        file_id = file_node['id']

        # Find all nodes contained in this file
        contains_edges = [e for e in cpg_data['edges']
                         if e['source'] == file_id and e.get('type') == 'contains']

        print(f"\nFile: {file_node.get('file_path')}")
        print(f"  Functions/Classes: {len(contains_edges)}")

        for edge in contains_edges:
            target_node = next((n for n in cpg_data['nodes']
                               if n['id'] == edge['target']), None)
            if target_node:
                node_type = target_node.get('type', 'unknown')
                node_name = target_node.get('name', 'unknown')
                print(f"    - [{node_type}] {node_name}")

    elif args.list_functions:
        print("\nAll Functions:")
        functions = [n for n in cpg_data['nodes']
                     if n.get('type') in ('function', 'method')]

        for i, func in enumerate(sorted(functions, key=lambda x: x.get('name', '')), 1):
            file_path = func.get('file_path', 'N/A')
            file_name = Path(file_path).name if file_path != 'N/A' else 'N/A'
            print(f"  {i:3d}. {func.get('name'):30s} [{file_name}]")

    else:
        print("Please specify a query option (--function, --file, --list-functions)")
        return 1

    return 0


def cmd_stats(args):
    """Show statistics for a CPG file."""
    print(f"Loading CPG from {args.cpg_file}...")

    try:
        with open(args.cpg_file, 'r') as f:
            cpg_data = json.load(f)
    except FileNotFoundError:
        print(f"Error: CPG file not found: {args.cpg_file}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON in CPG file: {e}", file=sys.stderr)
        return 1

    stats = cpg_data.get('statistics', {})

    print(f"\n{'=' * 70}")
    print(f"CPG STATISTICS: {cpg_data.get('name', 'Unnamed')}")
    print('=' * 70)

    print(f"\nOverview:")
    print(f"  Total Nodes:  {stats.get('total_nodes', 0):,}")
    print(f"  Total Edges:  {stats.get('total_edges', 0):,}")
    print(f"  Files:        {stats.get('files', 0)}")
    print(f"  Functions:    {stats.get('functions', 0)}")
    print(f"  Modules:      {stats.get('modules', 0)}")

    # Node type breakdown
    node_types = stats.get('node_types', {})
    if node_types:
        print(f"\nNode Types:")
        for node_type, count in sorted(node_types.items(), key=lambda x: -x[1]):
            print(f"  {node_type:20s}: {count:,}")

    # Edge type breakdown
    edge_types = stats.get('edge_types', {})
    if edge_types:
        print(f"\nEdge Types:")
        for edge_type, count in sorted(edge_types.items(), key=lambda x: -x[1]):
            print(f"  {edge_type:20s}: {count:,}")

    return 0


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Code Property Graph Generator and Query Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # Generate command
    generate_parser = subparsers.add_parser(
        "generate",
        help="Generate a CPG from source code directory"
    )
    generate_parser.add_argument(
        "directory",
        help="Directory containing source code to analyze"
    )
    generate_parser.add_argument(
        "-o", "--output",
        required=True,
        help="Output JSON file for the CPG"
    )
    generate_parser.add_argument(
        "-l", "--languages",
        nargs="+",
        default=["python", "javascript", "typescript"],
        help="Languages to analyze (default: python javascript typescript)"
    )
    generate_parser.add_argument(
        "-e", "--exclude",
        help="Comma-separated list of patterns to exclude (e.g., 'test_*,*_test.py')"
    )
    generate_parser.add_argument(
        "--max-file-size",
        type=int,
        default=1024 * 1024,
        help="Maximum file size in bytes (default: 1MB)"
    )
    generate_parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose output"
    )

    # Query command
    query_parser = subparsers.add_parser(
        "query",
        help="Query a CPG file"
    )
    query_parser.add_argument(
        "cpg_file",
        help="Path to CPG JSON file"
    )
    query_parser.add_argument(
        "-f", "--function",
        help="Query a specific function by name"
    )
    query_parser.add_argument(
        "--file",
        help="Query a specific file"
    )
    query_parser.add_argument(
        "--list-functions",
        action="store_true",
        help="List all functions in the CPG"
    )
    query_parser.add_argument(
        "--show-calls",
        action="store_true",
        help="Show functions called by the queried function"
    )
    query_parser.add_argument(
        "--show-called-by",
        action="store_true",
        help="Show functions that call the queried function"
    )

    # Stats command
    stats_parser = subparsers.add_parser(
        "stats",
        help="Show statistics for a CPG file"
    )
    stats_parser.add_argument(
        "cpg_file",
        help="Path to CPG JSON file"
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    # Execute command
    if args.command == "generate":
        return cmd_generate(args)
    elif args.command == "query":
        return cmd_query(args)
    elif args.command == "stats":
        return cmd_stats(args)
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())
