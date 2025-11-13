# Code Property Graph (CPG) Generator - Documentation

## Overview

The Code Property Graph (CPG) Generator is a comprehensive system that analyzes source code repositories and creates a unified property graph representing code structure, control flow, data flow, and calling relationships across multiple files.

### What is a Code Property Graph?

A Code Property Graph is a unified representation that combines:
- **Abstract Syntax Tree (AST)**: Structural code elements (functions, classes, imports)
- **Control Flow Graph (CFG)**: Execution paths within code
- **Program Dependence Graph (PDG)**: Data and control dependencies
- **Call Graph**: Inter-procedural calling relationships

The CPG enables powerful code analysis queries like:
- "Show me all functions that call `authenticate()`"
- "What functions are defined in this file?"
- "Find all data flows from user input to database queries"

## Quick Start

### Installation

```bash
# Install the package
pip install -e .
```

### Basic Usage

#### Generate a CPG

```bash
# Generate CPG for a Python project
cpg-generator generate /path/to/project --output project_cpg.json --languages python

# Generate CPG for a multi-language project
cpg-generator generate /path/to/project \
    --output project_cpg.json \
    --languages python javascript typescript \
    --verbose
```

#### Query the CPG

```bash
# Show statistics
cpg-generator stats project_cpg.json

# List all functions
cpg-generator query project_cpg.json --list-functions

# Query a specific function
cpg-generator query project_cpg.json \
    --function authenticate \
    --show-calls \
    --show-called-by

# Query a file
cpg-generator query project_cpg.json --file utils.py
```

### Python API

```python
from property_graph_engine.cpg import build_cpg

# Generate CPG
cpg = build_cpg(
    "/path/to/project",
    languages=["python", "javascript"],
    exclude_patterns=["test_*", "*.pyc"],
    verbose=True
)

# Query the CPG
print(f"Total nodes: {len(cpg)}")
print(f"Total functions: {cpg.get_statistics()['functions']}")

# Find all functions called by a specific function
calls = cpg.query_calls("module.py::main")
print(f"main() calls: {calls}")

# Find all callers of a function
callers = cpg.query_called_by("module.py::authenticate")
print(f"authenticate() is called by: {callers}")

# Get all functions in a file
functions = cpg.query_functions_in_file("/path/to/module.py")
print(f"Functions in module.py: {functions}")

# Export to JSON
cpg.to_json("output.json")
```

---

## CLI Reference

### `cpg-generator generate`

Generate a Code Property Graph from a source directory.

**Usage:**
```bash
cpg-generator generate <directory> [options]
```

**Arguments:**
- `directory`: Directory containing source code to analyze

**Options:**
- `-o, --output <file>`: Output JSON file for the CPG (required)
- `-l, --languages <lang1> <lang2>...`: Languages to analyze (default: python javascript typescript)
- `-e, --exclude <patterns>`: Comma-separated list of patterns to exclude (e.g., "test_*,*_test.py")
- `--max-file-size <bytes>`: Maximum file size in bytes (default: 1MB)
- `-v, --verbose`: Enable verbose output

**Examples:**
```bash
# Basic usage
cpg-generator generate ./src --output cpg.json

# Python only with exclusions
cpg-generator generate ./myapp \
    --output myapp.json \
    --languages python \
    --exclude "test_*,migrations/*,__pycache__"

# Multi-language with verbose output
cpg-generator generate ./project \
    --output project.json \
    --languages python javascript typescript \
    --verbose
```

### `cpg-generator query`

Query a CPG file for analysis.

**Usage:**
```bash
cpg-generator query <cpg_file> [options]
```

**Arguments:**
- `cpg_file`: Path to CPG JSON file

**Options:**
- `-f, --function <name>`: Query a specific function by name
- `--file <path>`: Query a specific file
- `--list-functions`: List all functions in the CPG
- `--show-calls`: Show functions called by the queried function
- `--show-called-by`: Show functions that call the queried function

**Examples:**
```bash
# List all functions
cpg-generator query cpg.json --list-functions

# Query a specific function
cpg-generator query cpg.json --function main

# Show call relationships
cpg-generator query cpg.json --function process_data --show-calls --show-called-by

# Query a file
cpg-generator query cpg.json --file src/utils.py
```

### `cpg-generator stats`

Show statistics for a CPG file.

**Usage:**
```bash
cpg-generator stats <cpg_file>
```

**Examples:**
```bash
cpg-generator stats cpg.json
```

**Output includes:**
- Total nodes and edges
- Node type breakdown (files, functions, classes, etc.)
- Edge type breakdown (calls, contains, imports, etc.)
- File and function counts

---

## Python API Reference

### `build_cpg()`

Convenience function to build a CPG from a directory.

```python
def build_cpg(
    directory: str,
    languages: Optional[List[str]] = None,
    exclude_patterns: Optional[List[str]] = None,
    max_file_size: int = 1024 * 1024,
    verbose: bool = False
) -> CodePropertyGraph
```

**Parameters:**
- `directory`: Path to source code directory
- `languages`: List of languages to analyze (default: ["python", "javascript", "typescript"])
- `exclude_patterns`: Patterns to exclude (e.g., ["test_*", "*.pyc"])
- `max_file_size`: Maximum file size in bytes (default: 1MB)
- `verbose`: Print progress messages

**Returns:**
- `CodePropertyGraph` instance

**Example:**
```python
cpg = build_cpg(
    "/path/to/project",
    languages=["python"],
    exclude_patterns=["test_*", "__pycache__"],
    verbose=True
)
```

### `CodePropertyGraph` Class

Main class representing a Code Property Graph.

#### Methods

##### `add_node(node_type, properties)`

Add a node to the CPG.

```python
node_id = cpg.add_node(
    CPGNodeType.FUNCTION,
    {
        NodeProperty.NAME: "my_function",
        NodeProperty.FILE_PATH: "module.py"
    }
)
```

##### `add_edge(source_id, target_id, edge_type, properties)`

Add an edge to the CPG.

```python
cpg.add_edge(file_node_id, func_node_id, CPGEdgeType.CONTAINS)
```

##### `get_node(node_id)`

Get a node's properties by ID.

```python
node = cpg.get_node(node_id)
print(node[NodeProperty.NAME])
```

##### `get_nodes_by_type(node_type)`

Get all nodes of a specific type.

```python
functions = cpg.get_nodes_by_type(CPGNodeType.FUNCTION)
classes = cpg.get_nodes_by_type(CPGNodeType.CLASS)
```

##### `get_edges_by_type(edge_type)`

Get all edges of a specific type.

```python
call_edges = cpg.get_edges_by_type(CPGEdgeType.CALLS)
```

##### `query_calls(function_name)`

Query all functions called by a function.

```python
# Without file qualifier (searches all files)
calls = cpg.query_calls("main")

# With file qualifier
calls = cpg.query_calls("module.py::main")
```

##### `query_called_by(function_name)`

Query all functions that call a function.

```python
callers = cpg.query_called_by("authenticate")
```

##### `query_functions_in_file(file_path)`

Get all functions defined in a file.

```python
functions = cpg.query_functions_in_file("/path/to/module.py")
```

##### `to_dict()`

Export CPG to a dictionary.

```python
cpg_dict = cpg.to_dict()
print(cpg_dict.keys())  # ['name', 'nodes', 'edges', 'statistics']
```

##### `to_json(output_file, indent)`

Export CPG to JSON format.

```python
# To string
json_str = cpg.to_json()

# To file
cpg.to_json("output.json", indent=2)
```

##### `get_statistics()`

Get statistics about the CPG.

```python
stats = cpg.get_statistics()
print(f"Nodes: {stats['total_nodes']}")
print(f"Edges: {stats['total_edges']}")
print(f"Functions: {stats['functions']}")
```

### `CPGGenerator` Class

Generator class for building CPGs from directories.

```python
from property_graph_engine.cpg.cpg_generator import CPGGenerator

generator = CPGGenerator()
cpg = generator.generate(
    directory="/path/to/code",
    languages=["python", "javascript"],
    exclude_patterns=["test_*"],
    verbose=True
)

# Get generation statistics
stats = generator.get_statistics()
print(f"Files parsed: {stats['files_parsed']}")
print(f"Parse time: {stats['parse_time']:.2f}s")
```

---

## CPG Schema

### Node Types

The CPG supports the following node types (from `CPGNodeType` enum):

- **`MODULE`**: A module or package
- **`FILE`**: A source file
- **`FUNCTION`**: A function definition
- **`METHOD`**: A class method
- **`CLASS`**: A class definition
- **`PARAMETER`**: Function parameter
- **`VARIABLE`**: Variable definition
- **`IMPORT`**: Import statement
- **`CALL`**: Function call site
- **`LITERAL`**: Literal value
- **`EXPRESSION`**: Expression node
- **`STATEMENT`**: Statement node
- **`BLOCK`**: Code block
- **`CONDITIONAL`**: If/else statement
- **`LOOP`**: For/while loop
- **`RETURN`**: Return statement
- **`EXCEPTION`**: Exception handling
- **`DECORATOR`**: Decorator/annotation
- **`ASYNC`**: Async operation
- And more...

### Edge Types

The CPG supports the following edge types (from `CPGEdgeType` enum):

- **`CONTAINS`**: File contains function/class
- **`DEFINES`**: Definition relationship
- **`CONTROL_FLOW`**: Control flow edge
- **`DATA_FLOW`**: Data flow edge
- **`DEF_USE`**: Definition-use edge
- **`CALLS`**: Function call edge
- **`IMPORTS`**: Import relationship
- **`INHERITS`**: Class inheritance
- **`PARAMETER`**: Parameter relationship
- **`RETURN`**: Return edge
- **`THROWS`**: Exception throwing
- And more...

### Node Properties

Nodes can have the following properties (from `NodeProperty` enum):

- `ID`: Unique identifier
- `TYPE`: Node type
- `NAME`: Name of the element
- `FILE_PATH`: Path to source file
- `LINE_NUMBER`: Line number in source
- `COLUMN_NUMBER`: Column number in source
- `IS_ASYNC`: Whether function is async
- `PARAMETERS`: Function parameters
- `RETURN_TYPE`: Return type annotation
- `DOCSTRING`: Documentation string
- And more...

---

## Performance

### Benchmarks

Performance tested on the property-graph-engine codebase (~4,200 LOC):

- **Files**: 23 Python files
- **Nodes**: 334 graph nodes
- **Edges**: 311 graph edges
- **Time**: ~0.3 seconds
- **Throughput**: ~13,900 LOC/sec

### Performance Targets

The CPG generator is designed to handle:
- **100,000 LOC in < 5 minutes** (target: ~333 LOC/sec minimum)
- **Actual performance**: ~13,900 LOC/sec (41x faster than target)

### Scalability

Time complexity:
- **File Discovery**: O(n) where n = number of files
- **Parsing**: O(n*m) where m = average file size
- **Graph Construction**: O(f*c) where f = functions, c = avg calls per function
- **Cross-file Resolution**: O(f²) worst case (can be optimized)

Memory usage scales linearly with codebase size.

---

## Use Cases

### 1. Code Navigation

Find all places where a function is called:

```bash
cpg-generator query cpg.json --function send_email --show-called-by
```

### 2. Dependency Analysis

Understand which modules depend on each other:

```python
# Find all imports
imports = cpg.get_nodes_by_type(CPGNodeType.IMPORT)
for imp in imports:
    node = cpg.get_node(imp)
    print(f"{node['file_path']} imports {node.get('imports', [])}")
```

### 3. Refactoring Support

Before refactoring a function, find all its callers:

```python
function_name = "old_function"
callers = cpg.query_called_by(f"module.py::{function_name}")
print(f"Functions to update: {callers}")
```

### 4. Code Metrics

Calculate code metrics:

```python
stats = cpg.get_statistics()
functions_per_file = stats['functions'] / stats['files']
print(f"Average functions per file: {functions_per_file:.1f}")
```

### 5. Security Analysis

Find all functions that handle authentication:

```python
auth_funcs = []
for func_id in cpg.get_nodes_by_type(CPGNodeType.FUNCTION):
    node = cpg.get_node(func_id)
    if 'auth' in node.get('name', '').lower():
        auth_funcs.append(node['name'])
```

---

## Advanced Usage

### Filtering by Language

```bash
# Python only
cpg-generator generate ./src --output cpg.json --languages python

# Multi-language
cpg-generator generate ./src --output cpg.json \
    --languages python javascript typescript tsx
```

### Excluding Files

```bash
# Exclude test files and migrations
cpg-generator generate ./myapp --output cpg.json \
    --exclude "test_*,*_test.py,migrations/*,__pycache__"
```

### Large File Handling

```bash
# Increase max file size to 5MB
cpg-generator generate ./src --output cpg.json --max-file-size 5242880
```

### Programmatic Generation

```python
from property_graph_engine.cpg.cpg_generator import CPGGenerator

generator = CPGGenerator()

# Custom generation with all options
cpg = generator.generate(
    directory="/path/to/code",
    languages=["python", "javascript", "typescript"],
    exclude_patterns=["test_*", "*.min.js", "node_modules"],
    max_file_size=2 * 1024 * 1024,  # 2MB
    verbose=True
)

# Access generation statistics
stats = generator.get_statistics()
print(f"Processed {stats['files_parsed']} files")
print(f"Found {stats['total_lines']:,} lines of code")
print(f"Parse time: {stats['parse_time']:.2f}s")
print(f"Total time: {stats['total_time']:.2f}s")

# Export with custom formatting
cpg.to_json("custom_cpg.json", indent=4)
```

---

## Limitations

1. **Language Support**: Currently optimized for Python, JavaScript, and TypeScript
2. **Cross-file Resolution**: Basic implementation; advanced features (e.g., resolving dynamic imports) are limited
3. **Indirect Calls**: Doesn't handle function pointers or dynamic dispatch
4. **Type Information**: Limited type inference (uses annotations when available)
5. **Interprocedural Analysis**: PDG is intraprocedural (within single functions)

---

## Future Enhancements

- [ ] Enhanced cross-file reference resolution
- [ ] Type inference and propagation
- [ ] Advanced data flow analysis (taint analysis)
- [ ] Support for more languages (Go, Rust, Java, C++)
- [ ] Query language (e.g., Cypher-like syntax)
- [ ] Incremental CPG updates
- [ ] CPG diffing for change analysis
- [ ] Integration with CI/CD pipelines
- [ ] Visualization tools

---

## Troubleshooting

### Issue: Files not being scanned

**Solution**: Check exclude patterns and file extensions
```bash
cpg-generator generate ./src --verbose
# Look for "Scanning directory" output to see what's being excluded
```

### Issue: Parse errors

**Solution**: Check syntax of source files
```bash
# Enable verbose mode to see which files fail
cpg-generator generate ./src --output cpg.json --verbose
```

### Issue: Large memory usage

**Solution**: Reduce max file size or exclude large files
```bash
cpg-generator generate ./src \
    --output cpg.json \
    --max-file-size 524288 \  # 512KB
    --exclude "*.min.js,*.bundle.js"
```

---

## Examples

### Example 1: Analyze a Python Package

```bash
# Generate CPG for Flask
cpg-generator generate ~/Projects/flask/src/flask \
    --output flask_cpg.json \
    --languages python \
    --exclude "test_*" \
    --verbose

# Show statistics
cpg-generator stats flask_cpg.json

# Find all route handlers
cpg-generator query flask_cpg.json --list-functions | grep route
```

### Example 2: Multi-Language Project

```bash
# Analyze a full-stack project
cpg-generator generate ./myapp \
    --output myapp_cpg.json \
    --languages python javascript typescript \
    --exclude "node_modules,dist,build,*.min.js" \
    --verbose

# Query API endpoints
cpg-generator query myapp_cpg.json --function api_endpoint --show-calls
```

### Example 3: Python API Usage

```python
from property_graph_engine.cpg import build_cpg

# Build CPG
cpg = build_cpg("./myproject", languages=["python"])

# Analyze function calls
all_functions = cpg.get_nodes_by_type(CPGNodeType.FUNCTION)
print(f"Total functions: {len(all_functions)}")

# Find most called function
call_counts = {}
for func_id in all_functions:
    node = cpg.get_node(func_id)
    name = node.get('name')
    callers = cpg.query_called_by(f"{node['file_path']}::{name}")
    call_counts[name] = len(callers)

most_called = max(call_counts.items(), key=lambda x: x[1])
print(f"Most called function: {most_called[0]} ({most_called[1]} callers)")
```

---

## See Also

- [Parser Documentation](README.md) - Tree-sitter AST parser
- [Static Analysis Documentation](STATIC_ANALYSIS.md) - CFG, PDG, Call Graph
- [Test Results](TEST_RESULTS.md) - Comprehensive test coverage

---

*Last Updated: 2024*
*Version: 0.1.0*
