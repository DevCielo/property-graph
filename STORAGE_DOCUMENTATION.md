## Graph Database Storage Layer - Documentation

## Overview

The Graph Database Storage Layer provides efficient persistence and querying of Code Property Graphs using SQLite as the backend. It's optimized for fast lookups, neighbor traversal, and pattern matching queries.

### Key Features

- **Fast Lookups**: Single-node lookups in < 1ms (target: <10ms)
- **Efficient Traversal**: 2-hop neighborhood queries in ~100ms
- **Caching**: Adjacency list caching for frequently accessed paths
- **Indexing**: Comprehensive indexes on node names, types, and file paths
- **Pattern Matching**: Find subgraphs matching specific patterns
- **Zero Dependencies**: Uses Python's built-in sqlite3 module

## Quick Start

### Basic Usage

```python
from property_graph_engine.cpg import build_cpg
from property_graph_engine.storage import GraphDB

# Generate a CPG from source code
cpg = build_cpg("/path/to/project", languages=["python"])

# Create database and insert CPG
db = GraphDB("project.db")
db.insert_graph(cpg)

# Query the database
node = db.get_node_by_name("authenticate")
neighbors = db.get_neighbors(node["id"], edge_type="calls", direction="outgoing")

# Get statistics
stats = db.get_statistics()
print(f"Nodes: {stats['node_count']}, Edges: {stats['edge_count']}")
```

### Complete Example

```python
from property_graph_engine.cpg import build_cpg
from property_graph_engine.storage import GraphDB

# Build CPG from source code
cpg = build_cpg(
    "./myproject",
    languages=["python", "javascript"],
    exclude_patterns=["test_*", "*.min.js"]
)

# Create and populate database
db = GraphDB("myproject.db", cache_size=1000)
result = db.insert_graph(cpg)

print(f"Inserted {result['nodes_inserted']} nodes in {result['time_seconds']:.2f}s")

# Find a specific function
auth_func = db.get_node_by_name("authenticate", node_type="function")
if auth_func:
    print(f"Found: {auth_func['name']} in {auth_func['file_path']}")

    # Find what calls it
    callers = db.get_neighbors(
        auth_func["id"],
        edge_type="calls",
        direction="incoming"
    )
    print(f"Called by {len(callers)} functions:")
    for caller in callers:
        print(f"  - {caller['name']}")

# Query all test functions
test_functions = db.query_nodes(
    node_type="function",
    name_pattern="test_%"
)
print(f"Found {len(test_functions)} test functions")

# Find call chains (pattern matching)
# Example: find all 2-hop call paths from main()
main_func = db.get_node_by_name("main")
if main_func:
    pattern = [("out", "calls"), ("out", "calls")]
    paths = db.query_pattern(main_func["id"], pattern)
    print(f"Found {len(paths)} 2-hop call paths from main()")
```

---

## API Reference

### `GraphDB` Class

Main class for graph database operations.

#### Constructor

```python
GraphDB(db_path: str, cache_size: int = 1000)
```

**Parameters:**
- `db_path`: Path to SQLite database file (will be created if doesn't exist)
- `cache_size`: Maximum number of adjacency lists to cache (default: 1000)

**Example:**
```python
db = GraphDB("cpg.db", cache_size=2000)
```

---

### CRUD Operations

#### `insert_graph(cpg, clear_existing=True)`

Insert a Code Property Graph into the database.

**Parameters:**
- `cpg`: `CodePropertyGraph` instance to insert
- `clear_existing`: If True, clear existing data before inserting

**Returns:**
Dictionary with insertion statistics:
- `nodes_inserted`: Number of nodes inserted
- `edges_inserted`: Number of edges inserted
- `time_seconds`: Time taken for insertion
- `nodes_per_second`: Insertion throughput

**Example:**
```python
cpg = build_cpg("/path/to/code")
result = db.insert_graph(cpg)
print(f"Inserted {result['nodes_inserted']} nodes")
print(f"Throughput: {result['nodes_per_second']:.0f} nodes/sec")
```

#### `get_node(node_id)`

Get a single node by ID.

**Parameters:**
- `node_id`: Unique identifier of the node

**Returns:**
- Dictionary with node properties, or `None` if not found

**Example:**
```python
node = db.get_node("cpg_node_42")
if node:
    print(f"Type: {node['type']}, Name: {node['name']}")
```

#### `get_node_by_name(name, node_type=None)`

Get a node by name, optionally filtered by type.

**Parameters:**
- `name`: Name of the node to find
- `node_type`: Optional type filter (e.g., "function", "class")

**Returns:**
- First matching node, or `None` if not found

**Example:**
```python
# Find any node named "authenticate"
node = db.get_node_by_name("authenticate")

# Find specifically a function named "authenticate"
func = db.get_node_by_name("authenticate", node_type="function")

# Find a class
class_node = db.get_node_by_name("User", node_type="class")
```

---

### Neighbor Queries

#### `get_neighbors(node_id, edge_type=None, direction="outgoing", limit=None)`

Get all neighbors of a node.

**Parameters:**
- `node_id`: ID of the node to get neighbors for
- `edge_type`: Optional edge type filter (e.g., "calls", "contains")
- `direction`: Direction of edges to follow:
  - `"outgoing"`: Follow edges leaving the node
  - `"incoming"`: Follow edges entering the node
  - `"both"`: Follow edges in both directions
- `limit`: Maximum number of neighbors to return

**Returns:**
- List of neighbor nodes (as dictionaries)

**Examples:**
```python
# Get all functions called by a function
callees = db.get_neighbors(
    func_id,
    edge_type="calls",
    direction="outgoing"
)

# Get all functions that call this function
callers = db.get_neighbors(
    func_id,
    edge_type="calls",
    direction="incoming"
)

# Get all connected nodes regardless of direction
connected = db.get_neighbors(
    node_id,
    direction="both"
)

# Limit results
top_5 = db.get_neighbors(
    node_id,
    edge_type="calls",
    direction="outgoing",
    limit=5
)
```

---

### Advanced Queries

#### `query_nodes(node_type=None, name_pattern=None, file_path=None, limit=None)`

Query nodes by various criteria.

**Parameters:**
- `node_type`: Filter by node type
- `name_pattern`: Filter by name (supports SQL LIKE patterns with `%` and `_`)
- `file_path`: Filter by file path (supports SQL LIKE patterns)
- `limit`: Maximum number of results

**Returns:**
- List of matching nodes

**Examples:**
```python
# Find all functions
functions = db.query_nodes(node_type="function")

# Find all test functions (name starts with "test_")
test_funcs = db.query_nodes(
    node_type="function",
    name_pattern="test_%"
)

# Find all nodes in a specific file
utils_nodes = db.query_nodes(file_path="/src/utils.py")

# Find functions in src directory
src_funcs = db.query_nodes(
    node_type="function",
    file_path="/src/%"
)

# Get first 10 classes
classes = db.query_nodes(
    node_type="class",
    limit=10
)
```

#### `query_pattern(start_node_id, pattern)`

Find paths matching a specific pattern from a start node.

**Parameters:**
- `start_node_id`: ID of the starting node
- `pattern`: List of `(direction, edge_type)` tuples where:
  - `direction`: `"out"` (outgoing) or `"in"` (incoming)
  - `edge_type`: Type of edge to traverse

**Returns:**
- List of paths, where each path is a list of node IDs

**Examples:**
```python
# Find all 2-hop call chains: A calls B calls C
pattern = [("out", "calls"), ("out", "calls")]
paths = db.query_pattern(start_node_id, pattern)

for path in paths:
    print(f"Path: {' -> '.join(path)}")

# Find functions that are called by this function's callers
# (incoming call, then outgoing call)
pattern = [("in", "calls"), ("out", "calls")]
related_funcs = db.query_pattern(func_id, pattern)

# Find 3-hop paths
pattern = [
    ("out", "calls"),
    ("out", "calls"),
    ("out", "calls")
]
deep_paths = db.query_pattern(root_id, pattern)
```

---

### Statistics and Utilities

#### `get_statistics()`

Get database statistics including cache performance.

**Returns:**
Dictionary with statistics:
- `node_count`: Total number of nodes
- `edge_count`: Total number of edges
- `node_types`: Distribution of node types
- `edge_types`: Distribution of edge types
- `cache_size`: Current cache size
- `cache_hits`: Number of cache hits
- `cache_misses`: Number of cache misses
- `cache_hit_rate`: Cache hit rate (0.0 to 1.0)

**Example:**
```python
stats = db.get_statistics()
print(f"Nodes: {stats['node_count']:,}")
print(f"Edges: {stats['edge_count']:,}")
print(f"Cache hit rate: {stats['cache_hit_rate']:.1%}")

print("\nNode types:")
for node_type, count in stats['node_types'].items():
    print(f"  {node_type}: {count}")

print("\nEdge types:")
for edge_type, count in stats['edge_types'].items():
    print(f"  {edge_type}: {count}")
```

#### `clear_cache()`

Clear the adjacency list cache.

**Example:**
```python
db.clear_cache()
print("Cache cleared")
```

#### `close()`

Close database and clear cache.

**Example:**
```python
db.close()
```

---

## Database Schema

### Tables

#### `nodes` Table

Stores all graph nodes.

| Column | Type | Description |
|--------|------|-------------|
| `id` | TEXT | Primary key, unique node identifier |
| `type` | TEXT | Node type (function, class, etc.) |
| `name` | TEXT | Node name (nullable) |
| `file_path` | TEXT | Source file path (nullable) |
| `line_number` | INTEGER | Line number in source (nullable) |
| `column_number` | INTEGER | Column number in source (nullable) |
| `code_snippet` | TEXT | Code snippet (nullable) |
| `properties` | TEXT | Additional properties as JSON |

**Indexes:**
- `idx_nodes_type` on `type`
- `idx_nodes_name` on `name`
- `idx_nodes_file_path` on `file_path`
- `idx_nodes_name_type` on `(name, type)`

#### `edges` Table

Stores all graph edges.

| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER | Auto-increment primary key |
| `source_id` | TEXT | Source node ID (foreign key) |
| `target_id` | TEXT | Target node ID (foreign key) |
| `edge_type` | TEXT | Type of edge (calls, contains, etc.) |
| `properties` | TEXT | Additional properties as JSON |

**Indexes:**
- `idx_edges_source` on `source_id`
- `idx_edges_target` on `target_id`
- `idx_edges_type` on `edge_type`
- `idx_edges_source_type` on `(source_id, edge_type)`
- `idx_edges_target_type` on `(target_id, edge_type)`

#### `metadata` Table

Stores database metadata.

| Column | Type | Description |
|--------|------|-------------|
| `key` | TEXT | Primary key |
| `value` | TEXT | Metadata value |

---

## Performance

### Benchmarks

Tested on property-graph-engine codebase:

| Operation | Performance | Target | Status |
|-----------|-------------|--------|---------|
| Single node lookup | 0.41ms avg | <10ms | ✅ 24x faster |
| 2-hop neighborhood | 98ms | <100ms | ✅ Met target |
| Bulk insert (1000 nodes) | 47,827 nodes/sec | >100 nodes/sec | ✅ 478x faster |
| Cache hit rate | 50% (typical) | >30% | ✅ Exceeded |

### Optimization Tips

1. **Use caching**: Repeated queries on the same nodes benefit from caching
   ```python
   # Increase cache size for large graphs
   db = GraphDB("large.db", cache_size=10000)
   ```

2. **Batch queries**: Query multiple nodes at once when possible
   ```python
   # Better: Query all at once
   functions = db.query_nodes(node_type="function")

   # Avoid: Individual lookups in a loop
   for name in function_names:
       db.get_node_by_name(name)  # Slower
   ```

3. **Use specific queries**: The more specific your query, the faster it runs
   ```python
   # Faster: Specific query
   func = db.get_node_by_name("auth", node_type="function")

   # Slower: Unfiltered query
   all_nodes = db.query_nodes()
   func = [n for n in all_nodes if n['name'] == 'auth'][0]
   ```

4. **Limit results**: Use the `limit` parameter to avoid fetching unnecessary data
   ```python
   # Get just the first 10 matches
   results = db.query_nodes(node_type="function", limit=10)
   ```

---

## Use Cases

### 1. Find Security-Critical Functions

```python
# Find all authentication-related functions
auth_funcs = db.query_nodes(
    node_type="function",
    name_pattern="%auth%"
)

for func in auth_funcs:
    # Find what calls them
    callers = db.get_neighbors(
        func["id"],
        edge_type="calls",
        direction="incoming"
    )
    print(f"{func['name']} is called by:")
    for caller in callers:
        print(f"  - {caller['name']} in {caller['file_path']}")
```

### 2. Analyze Call Dependencies

```python
# Find all functions called by main()
main = db.get_node_by_name("main", node_type="function")
if main:
    # Direct dependencies
    direct = db.get_neighbors(
        main["id"],
        edge_type="calls",
        direction="outgoing"
    )

    # Transitive dependencies (2 levels deep)
    transitive = set()
    for dep in direct:
        sub_deps = db.get_neighbors(
            dep["id"],
            edge_type="calls",
            direction="outgoing"
        )
        transitive.update(d["id"] for d in sub_deps)

    print(f"main() has {len(direct)} direct dependencies")
    print(f"and {len(transitive)} transitive dependencies")
```

### 3. Find Unused Functions

```python
# Find functions that are never called
all_functions = db.query_nodes(node_type="function")

unused = []
for func in all_functions:
    callers = db.get_neighbors(
        func["id"],
        edge_type="calls",
        direction="incoming"
    )
    if not callers and func["name"] != "main":
        unused.append(func)

print(f"Found {len(unused)} unused functions:")
for func in unused:
    print(f"  - {func['name']} in {func['file_path']}")
```

### 4. Map Import Dependencies

```python
# Find all files and their imports
files = db.query_nodes(node_type="file")

for file_node in files:
    imports = db.get_neighbors(
        file_node["id"],
        edge_type="imports",
        direction="outgoing"
    )
    if imports:
        print(f"{file_node['file_path']} imports:")
        for imp in imports:
            print(f"  - {imp['name']}")
```

### 5. Find Complex Call Chains

```python
# Find all 3-hop call chains from a root function
root = db.get_node_by_name("process_request")

if root:
    pattern = [
        ("out", "calls"),
        ("out", "calls"),
        ("out", "calls")
    ]

    chains = db.query_pattern(root["id"], pattern)

    print(f"Found {len(chains)} 3-hop call chains:")
    for chain in chains[:10]:  # Show first 10
        # Fetch node names
        names = []
        for node_id in chain:
            node = db.get_node(node_id)
            names.append(node["name"] if node else "unknown")

        print(f"  {' -> '.join(names)}")
```

---

## Troubleshooting

### Issue: Database file is locked

**Cause**: Multiple processes trying to access the same database file.

**Solution**: Use one GraphDB instance per database file, or enable WAL mode:
```python
import sqlite3
conn = sqlite3.connect("cpg.db")
conn.execute("PRAGMA journal_mode=WAL")
conn.close()
```

### Issue: Slow queries

**Possible causes:**
1. Cache too small
2. Database not indexed properly
3. Too many results being fetched

**Solutions:**
```python
# Increase cache size
db = GraphDB("large.db", cache_size=10000)

# Use limits
results = db.query_nodes(node_type="function", limit=100)

# Clear and rebuild database to ensure indexes are created
db.insert_graph(cpg, clear_existing=True)
```

### Issue: Out of memory

**Cause**: Loading too much data at once.

**Solution**: Use pagination or streaming:
```python
# Instead of loading all at once
all_nodes = db.query_nodes(node_type="function")  # Could be huge

# Paginate
batch_size = 100
offset = 0
while True:
    batch = db.query_nodes(
        node_type="function",
        limit=batch_size
    )
    if not batch:
        break

    # Process batch
    for node in batch:
        process(node)
```

---

## Advanced Usage

### Custom Connection Pool

For high-concurrency scenarios:

```python
import sqlite3
from contextlib import contextmanager

class PooledGraphDB(GraphDB):
    @contextmanager
    def get_connection(self):
        conn = sqlite3.connect(
            self.db_path,
            check_same_thread=False
        )
        try:
            yield conn
        finally:
            conn.close()
```

### Read-Only Access

For safe concurrent reads:

```python
import sqlite3

# Open in read-only mode
conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
```

---

## See Also

- **[CPG Documentation](CPG_DOCUMENTATION.md)** - Code Property Graph generation
- **[Static Analysis](STATIC_ANALYSIS.md)** - CFG, PDG, Call Graph
- **[README](README.md)** - Main project documentation

---

*Last Updated: 2024*
*Version: 0.1.0*
