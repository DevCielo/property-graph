#!/usr/bin/env python3
"""
Demonstration of Graph Database Storage Layer.

This script shows how to use the GraphDB storage layer to persist and query
Code Property Graphs efficiently.
"""

import tempfile
import time
from pathlib import Path

from property_graph_engine.cpg import build_cpg
from property_graph_engine.storage import GraphDB


def create_sample_project():
    """Create a sample Python project for demonstration."""
    tmpdir = Path(tempfile.mkdtemp(prefix="storage_demo_"))

    # Create main.py
    (tmpdir / "main.py").write_text(
        """
import utils
from database import save_to_db, load_from_db

def main():
    '''Main entry point.'''
    data = get_input()
    if utils.validate(data):
        processed = utils.process(data)
        save_to_db(processed)
        print("Success!")
    else:
        print("Invalid input")

def get_input():
    '''Get user input.'''
    return input("Enter data: ")

def display_results():
    '''Display stored results.'''
    results = load_from_db()
    for item in results:
        print(f"  - {item}")
"""
    )

    # Create utils.py
    (tmpdir / "utils.py").write_text(
        """
def validate(data):
    '''Validate input data.'''
    if not data or len(data) < 3:
        return False
    return True

def process(data):
    '''Process the data.'''
    cleaned = clean_data(data)
    transformed = transform_data(cleaned)
    return enrich_data(transformed)

def clean_data(data):
    '''Remove whitespace.'''
    return data.strip()

def transform_data(data):
    '''Convert to uppercase.'''
    return data.upper()

def enrich_data(data):
    '''Add metadata.'''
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
DATABASE = []

def save_to_db(data):
    '''Save data to database.'''
    DATABASE.append(data)
    persist_to_disk()

def load_from_db():
    '''Load all data from database.'''
    load_from_disk()
    return DATABASE.copy()

def persist_to_disk():
    '''Persist database to disk.'''
    pass

def load_from_disk():
    '''Load database from disk.'''
    pass
"""
    )

    return tmpdir


def main():
    """Run the storage demonstration."""
    print("=" * 80)
    print("GRAPH DATABASE STORAGE LAYER DEMONSTRATION")
    print("=" * 80)

    # Create sample project
    print("\n1. Creating sample project...")
    project_dir = create_sample_project()
    print(f"   Created project at: {project_dir}")

    # Generate CPG
    print("\n2. Generating Code Property Graph...")
    start = time.time()
    cpg = build_cpg(str(project_dir), languages=["python"], verbose=False)
    cpg_time = time.time() - start
    print(f"   ✓ CPG generated in {cpg_time:.3f}s")

    # Create database
    db_path = project_dir / "cpg.db"
    print(f"\n3. Creating database: {db_path}")
    db = GraphDB(str(db_path), cache_size=500)

    # Insert CPG
    print("\n4. Inserting CPG into database...")
    result = db.insert_graph(cpg)
    print(f"   ✓ Inserted {result['nodes_inserted']} nodes")
    print(f"   ✓ Inserted {result['edges_inserted']} edges")
    print(f"   ✓ Time: {result['time_seconds']:.3f}s")
    print(f"   ✓ Throughput: {result['nodes_per_second']:.0f} nodes/sec")

    # Show statistics
    print("\n5. Database Statistics:")
    stats = db.get_statistics()
    print(f"   Total Nodes:  {stats['node_count']}")
    print(f"   Total Edges:  {stats['edge_count']}")

    print("\n   Node Types:")
    for node_type, count in sorted(stats['node_types'].items()):
        print(f"      {node_type:15s}: {count}")

    # Query by node type
    print("\n6. Querying Functions:")
    functions = db.query_nodes(node_type="function")
    print(f"   Found {len(functions)} functions:")
    for func in sorted(functions, key=lambda x: x.get("name", "")):
        file_name = Path(func.get("file_path", "")).name
        print(f"      - {func.get('name'):20s} [{file_name}]")

    # Find specific function
    print("\n7. Finding 'main' function:")
    main_func = db.get_node_by_name("main", node_type="function")
    if main_func:
        print(f"   ✓ Found: {main_func['name']}")
        print(f"     File: {main_func['file_path']}")
        print(f"     ID: {main_func['id']}")

        # Get functions called by main
        print(f"\n   Functions called by main():")
        callees = db.get_neighbors(
            main_func["id"], edge_type="calls", direction="outgoing"
        )
        if callees:
            for callee in callees:
                print(f"      - {callee['name']}")
        else:
            print("      (No calls tracked - may need improved call graph)")

        # Get what calls main
        print(f"\n   Functions that call main():")
        callers = db.get_neighbors(
            main_func["id"], edge_type="calls", direction="incoming"
        )
        if callers:
            for caller in callers:
                print(f"      - {caller['name']}")
        else:
            print("      (No callers found - main is likely entry point)")

    # Query with pattern
    print("\n8. Querying with name pattern:")
    data_funcs = db.query_nodes(name_pattern="%data%")
    print(f"   Found {len(data_funcs)} functions with 'data' in name:")
    for func in data_funcs:
        print(f"      - {func['name']}")

    # Find process chain
    print("\n9. Analyzing 'process' function:")
    process_func = db.get_node_by_name("process", node_type="function")
    if process_func:
        print(f"   ✓ Found: {process_func['name']}")

        # What does process call?
        callees = db.get_neighbors(
            process_func["id"], edge_type="calls", direction="outgoing"
        )
        print(f"   Calls {len(callees)} functions:")
        for callee in callees:
            print(f"      - {callee['name']}")

    # Performance test
    print("\n10. Performance Test:")

    # Test single node lookup
    test_runs = 100
    lookup_times = []
    for _ in range(test_runs):
        start = time.perf_counter()
        db.get_node_by_name("process")
        elapsed = (time.perf_counter() - start) * 1000
        lookup_times.append(elapsed)

    avg_lookup = sum(lookup_times) / len(lookup_times)
    max_lookup = max(lookup_times)
    print(f"   Single node lookup ({test_runs} runs):")
    print(f"      Average: {avg_lookup:.3f}ms")
    print(f"      Max: {max_lookup:.3f}ms")
    print(f"      Status: {'✓ PASS' if avg_lookup < 10 else '✗ FAIL'} (target: <10ms)")

    # Test caching
    print("\n11. Cache Performance:")
    print(f"   Before cache warmup:")
    print(f"      Hit rate: {stats['cache_hit_rate']:.1%}")

    # Warm up cache
    for func in functions[:10]:
        db.get_neighbors(func["id"], edge_type="calls", direction="outgoing")
        db.get_neighbors(func["id"], edge_type="calls", direction="outgoing")  # Hit cache

    new_stats = db.get_statistics()
    print(f"   After cache warmup:")
    print(f"      Hit rate: {new_stats['cache_hit_rate']:.1%}")
    print(f"      Hits: {new_stats['cache_hits']}")
    print(f"      Misses: {new_stats['cache_misses']}")

    # Pattern matching example
    print("\n12. Pattern Matching:")
    if main_func:
        # Find 2-hop call chains
        pattern = [("out", "calls"), ("out", "calls")]
        paths = db.query_pattern(main_func["id"], pattern)

        if paths:
            print(f"   Found {len(paths)} 2-hop call chains from main():")
            for path in paths[:5]:  # Show first 5
                names = []
                for node_id in path:
                    node = db.get_node(node_id)
                    names.append(node["name"] if node else "unknown")
                print(f"      {' -> '.join(names)}")
        else:
            print("   No 2-hop call chains found")

    # Summary
    print("\n" + "=" * 80)
    print("DEMONSTRATION COMPLETE")
    print("=" * 80)
    print(f"\nProject directory: {project_dir}")
    print(f"Database file: {db_path}")
    print(f"Database size: {db_path.stat().st_size:,} bytes")

    print(f"\nPerformance Summary:")
    print(f"  CPG Generation: {cpg_time:.3f}s")
    print(f"  Database Insert: {result['time_seconds']:.3f}s")
    print(f"  Average Lookup: {avg_lookup:.3f}ms")
    print(f"  Cache Hit Rate: {new_stats['cache_hit_rate']:.1%}")

    print(f"\nYou can explore the database using:")
    print(f"  sqlite3 {db_path}")
    print(f"  SELECT * FROM nodes LIMIT 10;")
    print(f"  SELECT * FROM edges LIMIT 10;")

    print(f"\nTo clean up:")
    print(f"  rm -rf {project_dir}")


if __name__ == "__main__":
    main()
