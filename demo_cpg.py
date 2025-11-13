#!/usr/bin/env python3
"""
Demonstration of Code Property Graph (CPG) generation and querying.

This script shows how to use the CPG Generator to analyze a codebase
and query the resulting property graph.
"""

import tempfile
from pathlib import Path

from property_graph_engine.cpg import build_cpg
from property_graph_engine.cpg.cpg_schema import CPGNodeType


def create_sample_project():
    """Create a sample multi-file Python project."""
    tmpdir = Path(tempfile.mkdtemp(prefix="cpg_demo_"))

    # Create main.py
    (tmpdir / "main.py").write_text(
        """
from utils import validate_input, process_data
from database import save_result

def main():
    '''Main entry point.'''
    data = get_user_input()
    if validate_input(data):
        result = process_data(data)
        save_result(result)
        print("Success!")
    else:
        print("Invalid input")

def get_user_input():
    '''Get input from user.'''
    return input("Enter data: ")

if __name__ == "__main__":
    main()
"""
    )

    # Create utils.py
    (tmpdir / "utils.py").write_text(
        """
def validate_input(data):
    '''Validate user input.'''
    if not data:
        return False
    if len(data) < 3:
        return False
    return True

def process_data(data):
    '''Process the validated data.'''
    result = transform_data(data)
    result = enrich_data(result)
    return result

def transform_data(data):
    '''Transform data to uppercase.'''
    return data.upper()

def enrich_data(data):
    '''Add metadata to data.'''
    return {
        "value": data,
        "length": len(data),
        "processed": True
    }
"""
    )

    # Create database.py
    (tmpdir / "database.py").write_text(
        """
import json

def save_result(result):
    '''Save result to database.'''
    connection = get_connection()
    write_to_db(connection, result)
    close_connection(connection)

def get_connection():
    '''Get database connection.'''
    return {"host": "localhost", "db": "mydb"}

def write_to_db(connection, data):
    '''Write data to database.'''
    print(f"Writing to {connection['db']}: {data}")

def close_connection(connection):
    '''Close database connection.'''
    print("Connection closed")
"""
    )

    return tmpdir


def main():
    """Run the CPG demonstration."""
    print("=" * 80)
    print("CODE PROPERTY GRAPH (CPG) DEMONSTRATION")
    print("=" * 80)

    # Create sample project
    print("\n1. Creating sample project...")
    project_dir = create_sample_project()
    print(f"   Created project at: {project_dir}")

    # List files
    files = list(project_dir.glob("*.py"))
    print(f"   Files: {', '.join(f.name for f in files)}")

    # Generate CPG
    print("\n2. Generating Code Property Graph...")
    cpg = build_cpg(
        str(project_dir),
        languages=["python"],
        verbose=False
    )
    print(f"   ✓ CPG generated successfully")

    # Show statistics
    print("\n3. CPG Statistics:")
    stats = cpg.get_statistics()
    print(f"   Total Nodes:  {stats['total_nodes']}")
    print(f"   Total Edges:  {stats['total_edges']}")
    print(f"   Files:        {stats['files']}")
    print(f"   Functions:    {stats['functions']}")

    # Show node type breakdown
    print("\n4. Node Type Breakdown:")
    for node_type, count in sorted(stats['node_types'].items()):
        print(f"   {node_type:20s}: {count}")

    # List all functions
    print("\n5. All Functions:")
    function_nodes = cpg.get_nodes_by_type(CPGNodeType.FUNCTION)
    functions = []
    for func_id in function_nodes:
        node = cpg.get_node(func_id)
        if node and node.get('name'):
            file_name = Path(node.get('file_path', '')).name
            functions.append((node['name'], file_name))

    for i, (name, file_name) in enumerate(sorted(functions), 1):
        print(f"   {i:2d}. {name:30s} [{file_name}]")

    # Query call relationships
    print("\n6. Call Graph Analysis:")

    # Find main function
    main_file = str(project_dir / "main.py")
    print(f"\n   Functions in main.py:")
    main_funcs = cpg.query_functions_in_file(main_file)
    for func in main_funcs:
        print(f"      - {func}")

    # Query what main() calls
    print(f"\n   main() calls:")
    main_calls = cpg.query_calls(f"{main_file}::main")
    if main_calls:
        for callee in main_calls:
            print(f"      - {callee}")
    else:
        print("      (No tracked calls - may be cross-file)")

    # Query what calls validate_input
    utils_file = str(project_dir / "utils.py")
    print(f"\n   Functions that call validate_input():")
    callers = cpg.query_called_by(f"{utils_file}::validate_input")
    if callers:
        for caller in callers:
            print(f"      - {caller}")
    else:
        print("      (No tracked callers)")

    # Demonstrate process_data call chain
    print(f"\n   process_data() calls:")
    process_calls = cpg.query_calls(f"{utils_file}::process_data")
    if process_calls:
        for callee in process_calls:
            print(f"      - {callee}")

    # Export to JSON
    print("\n7. Exporting CPG to JSON...")
    output_file = project_dir / "cpg.json"
    cpg.to_json(str(output_file))
    print(f"   ✓ Exported to: {output_file}")

    file_size = output_file.stat().st_size
    print(f"   File size: {file_size:,} bytes")

    # Summary
    print("\n" + "=" * 80)
    print("DEMONSTRATION COMPLETE")
    print("=" * 80)
    print(f"\nSample project: {project_dir}")
    print(f"CPG JSON file:  {output_file}")
    print(f"\nYou can query the CPG using:")
    print(f"  cpg-generator stats {output_file}")
    print(f"  cpg-generator query {output_file} --list-functions")
    print(f"  cpg-generator query {output_file} --function main --show-calls")

    # Cleanup option
    print(f"\nTo clean up the temporary files:")
    print(f"  rm -rf {project_dir}")


if __name__ == "__main__":
    main()
