"""
Command-line interface for the AST parser.

This module provides a CLI tool for parsing source code files and
outputting unified AST representations.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from property_graph_engine.parser.tree_sitter_parser import ParseError, TreeSitterParser


def parse_file_command(args):
    """Handle the parse-file command."""
    parser = TreeSitterParser()

    try:
        if args.output_format == "json":
            result = parser.parse_file_to_json(
                args.file,
                language=args.language,
                indent=None if args.compact else 2,
            )
            print(result)

        elif args.output_format == "summary":
            ast = parser.parse_file(args.file, language=args.language)
            print_summary(ast, args.file)

        elif args.output_format == "stats":
            ast = parser.parse_file(args.file, language=args.language)
            print_stats(ast, args.file)

    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except ParseError as e:
        print(f"Parse error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        sys.exit(1)


def parse_directory_command(args):
    """Handle the parse-directory command."""
    parser = TreeSitterParser()
    directory = Path(args.directory)

    if not directory.is_dir():
        print(f"Error: {directory} is not a directory", file=sys.stderr)
        sys.exit(1)

    # Find all matching files
    extensions = {
        ".py": "python",
        ".js": "javascript",
        ".mjs": "javascript",
        ".cjs": "javascript",
        ".ts": "typescript",
        ".tsx": "tsx",
    }

    files = []
    for ext, lang in extensions.items():
        if args.language is None or args.language == lang:
            files.extend(directory.rglob(f"*{ext}"))

    if not files:
        print(f"No matching files found in {directory}", file=sys.stderr)
        sys.exit(1)

    print(f"Found {len(files)} file(s) to parse")
    print()

    results = {"total_files": len(files), "successful": 0, "failed": 0, "files": []}

    for file_path in files:
        try:
            ast = parser.parse_file(file_path)
            results["successful"] += 1

            file_info = {
                "path": str(file_path),
                "status": "success",
                "functions": len(ast.get_all_function_names()),
                "classes": len(ast.get_all_class_names()),
                "imports": len(ast.get_imports()),
            }
            results["files"].append(file_info)

            if args.verbose:
                print(f"✓ {file_path}")

        except Exception as e:
            results["failed"] += 1
            file_info = {"path": str(file_path), "status": "failed", "error": str(e)}
            results["files"].append(file_info)

            if args.verbose:
                print(f"✗ {file_path}: {e}")

    print()
    print(f"Results: {results['successful']} successful, {results['failed']} failed")

    if args.output:
        with open(args.output, "w") as f:
            json.dump(results, f, indent=2)
        print(f"Detailed results written to {args.output}")


def benchmark_command(args):
    """Handle the benchmark command."""
    parser = TreeSitterParser()

    try:
        with open(args.file, "rb") as f:
            code = f.read()

        language = args.language
        if language is None:
            from property_graph_engine.parser.language_loader import get_language_loader

            loader = get_language_loader()
            language = loader.from_file_extension(args.file)
            if language is None:
                print(f"Error: Could not determine language for {args.file}", file=sys.stderr)
                sys.exit(1)
            language = language.value

        print(f"Benchmarking {args.file} ({language})...")
        print(f"Running {args.iterations} iterations...")
        print()

        results = parser.benchmark_parse(code, language, iterations=args.iterations)

        print(f"Min:    {results['min_ms']:.2f} ms")
        print(f"Max:    {results['max_ms']:.2f} ms")
        print(f"Mean:   {results['mean_ms']:.2f} ms")
        print(f"Median: {results['median_ms']:.2f} ms")

        # Calculate lines of code
        lines = code.decode("utf-8").count("\n") + 1
        print()
        print(f"Lines of code: {lines}")
        print(f"Performance: {results['mean_ms']:.2f} ms for {lines} lines")

        if results["mean_ms"] < 100 and lines >= 1000:
            print("✓ Meets performance target (<100ms for 1000 LOC)")
        elif lines >= 1000:
            print("✗ Does not meet performance target (<100ms for 1000 LOC)")

    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


def print_summary(ast, file_path):
    """Print a summary of the AST."""
    functions = ast.get_all_function_names()
    classes = ast.get_all_class_names()
    imports = ast.get_imports()

    print(f"File: {file_path}")
    print(f"Root node type: {ast.type.value}")
    print()
    print(f"Functions ({len(functions)}):")
    for func in functions[:10]:  # Limit to first 10
        print(f"  - {func}")
    if len(functions) > 10:
        print(f"  ... and {len(functions) - 10} more")
    print()
    print(f"Classes ({len(classes)}):")
    for cls in classes[:10]:
        print(f"  - {cls}")
    if len(classes) > 10:
        print(f"  ... and {len(classes) - 10} more")
    print()
    print(f"Imports: {len(imports)}")


def print_stats(ast, file_path):
    """Print statistics about the AST."""
    from collections import Counter

    def count_nodes_by_type(node, counter):
        counter[node.type.value] += 1
        for child in node.children:
            count_nodes_by_type(child, counter)

    counter = Counter()
    count_nodes_by_type(ast, counter)

    print(f"File: {file_path}")
    print()
    print(f"Total nodes: {sum(counter.values())}")
    print()
    print("Node type distribution:")
    for node_type, count in counter.most_common(15):
        print(f"  {node_type:20s} {count:6d}")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Property Graph Engine - AST Parser CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # Parse file command
    parse_parser = subparsers.add_parser("parse", help="Parse a single file")
    parse_parser.add_argument("file", help="Source file to parse")
    parse_parser.add_argument(
        "-l",
        "--language",
        choices=["python", "javascript", "typescript", "tsx"],
        help="Programming language (inferred from extension if not provided)",
    )
    parse_parser.add_argument(
        "-f",
        "--output-format",
        choices=["json", "summary", "stats"],
        default="summary",
        help="Output format (default: summary)",
    )
    parse_parser.add_argument(
        "-c", "--compact", action="store_true", help="Compact JSON output (no indentation)"
    )

    # Parse directory command
    dir_parser = subparsers.add_parser("parse-dir", help="Parse all files in a directory")
    dir_parser.add_argument("directory", help="Directory to parse")
    dir_parser.add_argument(
        "-l",
        "--language",
        choices=["python", "javascript", "typescript", "tsx"],
        help="Filter by programming language",
    )
    dir_parser.add_argument("-o", "--output", help="Output JSON file for results")
    dir_parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")

    # Benchmark command
    bench_parser = subparsers.add_parser("benchmark", help="Benchmark parsing performance")
    bench_parser.add_argument("file", help="Source file to benchmark")
    bench_parser.add_argument(
        "-l",
        "--language",
        choices=["python", "javascript", "typescript", "tsx"],
        help="Programming language (inferred from extension if not provided)",
    )
    bench_parser.add_argument(
        "-i",
        "--iterations",
        type=int,
        default=10,
        help="Number of iterations (default: 10)",
    )

    args = parser.parse_args()

    if args.command == "parse":
        parse_file_command(args)
    elif args.command == "parse-dir":
        parse_directory_command(args)
    elif args.command == "benchmark":
        benchmark_command(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
