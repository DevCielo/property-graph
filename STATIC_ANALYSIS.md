# Static Analysis Engine - Documentation

## Overview

The Property Graph Engine includes a comprehensive static analysis system that builds three types of program analysis graphs:

1. **Control Flow Graph (CFG)** - Represents all possible execution paths
2. **Program Dependence Graph (PDG)** - Tracks data and control dependencies
3. **Call Graph (CG)** - Shows interprocedural calling relationships

## Installation

```bash
pip install -e .
```

## Quick Start

```python
from property_graph_engine.parser import parse
from property_graph_engine.graph import build_cfg, build_pdg, build_call_graph, visualize_graph

# Parse code
code = """
def factorial(n):
    if n <= 1:
        return 1
    return n * factorial(n - 1)
"""
ast = parse(code, language="python")

# Build graphs
cfg = build_cfg(ast)
pdg = build_pdg(ast)
cg = build_call_graph(ast)

# Visualize
visualize_graph(cfg, "cfg.dot")
visualize_graph(pdg, "pdg.dot")
visualize_graph(cg, "cg.dot")
```

---

## Control Flow Graph (CFG)

### What is a CFG?

A Control Flow Graph represents all possible execution paths through code. It consists of:
- **Nodes**: Basic blocks (sequences of statements without branches)
- **Edges**: Possible control flow transitions

### Building a CFG

```python
from property_graph_engine.parser import parse
from property_graph_engine.graph import build_cfg

code = """
def check_value(x):
    if x > 0:
        return "positive"
    elif x < 0:
        return "negative"
    else:
        return "zero"
"""

ast = parse(code, language="python")
cfg = build_cfg(ast, name="check_value_cfg")

print(f"Nodes: {len(cfg.nodes)}")
print(f"Edges: {len(cfg.edges)}")
```

### CFG Node Types

- `ENTRY`: Entry point of the graph
- `EXIT`: Exit point of the graph
- `BASIC_BLOCK`: Sequence of statements
- `BRANCH`: Conditional branch (if/else)
- `LOOP_HEADER`: Loop entry point
- `EXCEPTION_HANDLER`: Exception handling block

### CFG Edge Types

- `CONTROL_FLOW`: Normal control flow
- `TRUE_BRANCH`: True branch of conditional
- `FALSE_BRANCH`: False branch of conditional
- `LOOP_BACK`: Back edge in a loop
- `RETURN`: Early return
- `BREAK`: Break statement
- `CONTINUE`: Continue statement
- `EXCEPTION`: Exception edge

### CFG API

```python
# Get entry/exit nodes
entry = cfg.entry_node
exit_node = cfg.exit_node

# Get specific node types
branches = cfg.get_branch_nodes()
loops = cfg.get_loop_headers()
blocks = cfg.get_basic_blocks()

# Get successors/predecessors
successors = cfg.get_successors(node_id)
predecessors = cfg.get_predecessors(node_id)

# Get edges by type
true_edges = cfg.get_edges_by_type(EdgeType.TRUE_BRANCH)
```

---

## Program Dependence Graph (PDG)

### What is a PDG?

A Program Dependence Graph tracks how data flows through a program:
- **Variable Definitions**: Where variables are assigned
- **Variable Uses**: Where variables are read
- **Def-Use Chains**: Connections from definitions to uses

### Building a PDG

```python
from property_graph_engine.parser import parse
from property_graph_engine.graph import build_pdg

code = """
def calculate(x, y):
    total = x + y
    result = total * 2
    return result
"""

ast = parse(code, language="python")
pdg = build_pdg(ast, name="calculate_pdg")

# Get def-use chains
chains = pdg.get_def_use_chains()
for var_name, pairs in chains.items():
    print(f"{var_name}: {len(pairs)} def-use pairs")
```

### PDG Node Types

- `STATEMENT`: A statement in the code
- `VARIABLE_DEF`: Variable definition/assignment
- `VARIABLE_USE`: Variable usage/reference

### PDG Edge Types

- `DATA_DEPENDENCY`: Data dependency between statements
- `DEF_USE`: Definition-use edge (def → use)
- `USE_DEF`: Use-definition edge (use → def)

### PDG API

```python
# Get variable definitions
defs = pdg.variable_defs["x"]  # All definitions of 'x'

# Get variable uses
uses = pdg.variable_uses["x"]  # All uses of 'x'

# Get def-use chains
chains = pdg.get_def_use_chains()
# Returns: Dict[str, List[Tuple[GraphNode, GraphNode]]]

# Get data dependency edges
data_edges = pdg.get_edges_by_type(EdgeType.DATA_DEPENDENCY)
```

### Reaching Definitions Analysis

The PDG builder performs reaching definitions analysis:

```python
code = """
x = 5      # def1
y = x + 1  # use1 of x
x = 10     # def2 (kills def1)
z = x + 2  # use2 of x (reaches from def2)
"""

ast = parse(code, language="python")
pdg = build_pdg(ast)

# The PDG tracks which definition reaches which use
chains = pdg.get_def_use_chains()
print(f"x has {len(chains['x'])} def-use pairs")
```

---

## Call Graph (CG)

### What is a Call Graph?

A Call Graph shows which functions call which other functions:
- **Function Nodes**: All defined functions
- **Call Site Nodes**: Individual function call locations
- **Call Edges**: Caller → Callee relationships

### Building a Call Graph

```python
from property_graph_engine.parser import parse
from property_graph_engine.graph import build_call_graph

code = """
def main():
    result = process(read_data())
    write_output(result)

def read_data():
    return [1, 2, 3]

def process(data):
    return [x * 2 for x in data]

def write_output(data):
    print(data)
"""

ast = parse(code, language="python")
cg = build_call_graph(ast, name="app_cg")

# Get calling relationships
callees = cg.get_callees("main")
print(f"main calls: {callees}")
```

### Call Graph Features

- **Interprocedural Analysis**: Tracks calls across functions
- **Recursive Functions**: Detects self-calls
- **Call Sites**: Individual call locations
- **Caller/Callee Tracking**: Bidirectional relationships

### Call Graph API

```python
# Get all functions
functions = cg.functions  # Dict[str, GraphNode]

# Get callees (functions called by X)
callees = cg.get_callees("main")

# Get callers (functions that call X)
callers = cg.get_callers("helper")

# Get all call sites
call_sites = cg.call_sites  # List[GraphNode]
```

---

## Visualization

### Generating DOT Files

```python
from property_graph_engine.graph import visualize_graph

# Visualize any graph type
dot_string = visualize_graph(cfg, "output.dot")

# Auto-render to PDF/PNG (requires graphviz installed)
dot_string = visualize_graph(cfg, "output.dot", render=True)
# Creates: output.dot, output.pdf, output.png
```

### Viewing Visualizations

Use Graphviz to render DOT files:

```bash
# Generate PNG
dot -Tpng cfg.dot -o cfg.png

# Generate PDF
dot -Tpdf cfg.dot -o cfg.pdf

# Generate SVG
dot -Tsvg cfg.dot -o cfg.svg

# Interactive viewing
xdot cfg.dot  # If xdot is installed
```

### Visualization Colors

**CFG Colors:**
- Entry/Exit: Green/Pink
- Basic Blocks: Light Blue
- Branches: Gold
- Loops: Hot Pink

**PDG Colors:**
- Statements: Light Gray
- Variable Defs: Pale Green
- Variable Uses: Peach

**Call Graph Colors:**
- Functions: Sky Blue (rounded boxes)
- Call Sites: Plum (ellipses)

---

## Complete Example

```python
from property_graph_engine.parser import parse
from property_graph_engine.graph import build_cfg, build_pdg, build_call_graph, visualize_graph

# Complex code sample
code = """
def factorial(n):
    '''Calculate factorial recursively.'''
    if n <= 1:
        return 1
    else:
        result = n * factorial(n - 1)
        return result

def fibonacci(n):
    '''Calculate Fibonacci number.'''
    if n <= 0:
        return 0
    elif n == 1:
        return 1
    else:
        a = 0
        b = 1
        for i in range(2, n + 1):
            temp = a + b
            a = b
            b = temp
        return b

def main():
    fact = factorial(5)
    fib = fibonacci(10)
    print(f"Factorial: {fact}, Fibonacci: {fib}")
"""

# Parse
print("Parsing code...")
ast = parse(code, language="python")

# Build all graphs
print("Building CFG...")
cfg = build_cfg(ast, name="example_cfg")

print("Building PDG...")
pdg = build_pdg(ast, name="example_pdg")

print("Building Call Graph...")
cg = build_call_graph(ast, name="example_cg")

# Print statistics
print(f"\nStatistics:")
print(f"  CFG: {len(cfg.nodes)} nodes, {len(cfg.edges)} edges")
print(f"  PDG: {len(pdg.nodes)} nodes, {len(pdg.edges)} edges")
print(f"  Call Graph: {len(cg.functions)} functions, {len(cg.call_sites)} call sites")

# Show call relationships
print(f"\nCall Relationships:")
for func_name in sorted(cg.functions.keys()):
    callees = cg.get_callees(func_name)
    if callees:
        print(f"  {func_name} → {callees}")

# Generate visualizations
visualize_graph(cfg, "output/cfg.dot")
visualize_graph(pdg, "output/pdg.dot")
visualize_graph(cg, "output/cg.dot")

print("\n✓ Visualizations saved to output/")
```

---

## API Reference

### Graph Classes

```python
class ControlFlowGraph(BaseGraph):
    entry_node: GraphNode
    exit_node: GraphNode

    def get_basic_blocks() -> List[GraphNode]
    def get_branch_nodes() -> List[GraphNode]
    def get_loop_headers() -> List[GraphNode]

class ProgramDependenceGraph(BaseGraph):
    variable_defs: Dict[str, List[GraphNode]]
    variable_uses: Dict[str, List[GraphNode]]

    def get_def_use_chains() -> Dict[str, List[Tuple[GraphNode, GraphNode]]]
    def add_variable_def(var_name: str, node: GraphNode)
    def add_variable_use(var_name: str, node: GraphNode)

class CallGraph(BaseGraph):
    functions: Dict[str, GraphNode]
    call_sites: List[GraphNode]

    def get_callees(func_name: str) -> List[str]
    def get_callers(func_name: str) -> List[str]
```

### Builder Functions

```python
def build_cfg(ast: ASTNode, name: str = "CFG") -> ControlFlowGraph
def build_pdg(ast: ASTNode, name: str = "PDG") -> ProgramDependenceGraph
def build_call_graph(ast: ASTNode, name: str = "CallGraph") -> CallGraph
```

### Visualization

```python
def visualize_graph(
    graph: BaseGraph,
    output_file: str = None,
    render: bool = False
) -> str
```

---

## Performance

### Benchmarks

Tested on test_analysis_module.py (13 functions, ~200 LOC):

- **CFG Build**: ~5ms
- **PDG Build**: ~15ms
- **Call Graph Build**: ~8ms
- **Total Analysis**: ~30ms

### Scalability

- **CFG**: O(n) where n = number of statements
- **PDG**: O(n*d) where d = average variable usage depth
- **Call Graph**: O(f*c) where f = functions, c = calls

---

## Limitations

1. **Language Support**: Currently optimized for Python; JavaScript/TypeScript supported with basic features
2. **Interprocedural PDG**: PDG is intraprocedural (within single functions)
3. **Indirect Calls**: Call graph doesn't handle function pointers or dynamic dispatch
4. **Exception Flow**: CFG has basic exception support

---

## Future Enhancements

- [ ] Interprocedural data flow analysis
- [ ] Points-to analysis
- [ ] Taint analysis
- [ ] Slice computation
- [ ] Path-sensitive analysis
- [ ] Symbolic execution support

---

## Examples

See these files for complete examples:
- `demo_static_analysis.py` - Comprehensive demonstration
- `test_analysis_module.py` - Test module with 13 functions
- `tests/test_graphs.py` - Unit tests with examples

---

## References

- **Control Flow Analysis**: Aho, Sethi, Ullman. "Compilers: Principles, Techniques, and Tools"
- **Data Flow Analysis**: Nielson, Nielson, Hankin. "Principles of Program Analysis"
- **Call Graphs**: Grove, Chambers. "A framework for call graph construction algorithms"

---

*Last Updated: 2024*
*Version: 0.1.0*
