"""
Example usage of the Property Graph Engine AST Parser.
"""

from property_graph_engine.parser import parse, TreeSitterParser


def basic_usage_example():
    """Demonstrate basic parser usage."""
    print("=" * 60)
    print("Basic Usage Example")
    print("=" * 60)

    code = """
def greet(name: str) -> str:
    '''Greet a person by name.'''
    return f"Hello, {name}!"

class Person:
    def __init__(self, name: str, age: int):
        self.name = name
        self.age = age

    def introduce(self) -> str:
        return f"I'm {self.name} and I'm {self.age} years old"
"""

    # Parse the code
    ast = parse(code, language="python")

    # Extract information
    print(f"\nRoot node type: {ast.type.value}")
    print(f"\nFunctions found: {ast.get_all_function_names()}")
    print(f"Classes found: {ast.get_all_class_names()}")
    print(f"Import statements: {len(ast.get_imports())}")


def javascript_example():
    """Demonstrate JavaScript parsing."""
    print("\n" + "=" * 60)
    print("JavaScript Parsing Example")
    print("=" * 60)

    js_code = """
function calculateSum(arr) {
    return arr.reduce((acc, val) => acc + val, 0);
}

class Calculator {
    constructor() {
        this.history = [];
    }

    add(a, b) {
        const result = a + b;
        this.history.push(result);
        return result;
    }
}
"""

    ast = parse(js_code, language="javascript")

    print(f"\nFunctions: {ast.get_all_function_names()}")
    print(f"Classes: {ast.get_all_class_names()}")


def detailed_analysis_example():
    """Demonstrate detailed AST analysis."""
    print("\n" + "=" * 60)
    print("Detailed Analysis Example")
    print("=" * 60)

    code = """
import os
from typing import List

def process_data(items: List[str]) -> dict:
    '''Process a list of items.'''
    result = {}
    for item in items:
        result[item] = len(item)
    return result
"""

    ast = parse(code, language="python")

    # Analyze functions
    from property_graph_engine.ast.ast_node import NodeType

    functions = ast.find_nodes_by_type(NodeType.FUNCTION)

    for func in functions:
        print(f"\nFunction: {func.name}")
        print(f"  Location: Line {func.location.start_line} - {func.location.end_line}")
        print(f"  Parameters: {func.metadata.get('parameters', [])}")
        print(f"  Return type: {func.metadata.get('return_type', 'N/A')}")
        print(f"  Docstring: {func.metadata.get('docstring', 'N/A')}")

    # Analyze imports
    imports = ast.get_imports()
    print(f"\nImports ({len(imports)}):")
    for imp in imports:
        print(f"  - {imp.original_type}: {imp.metadata.get('imports', [])}")


def json_export_example():
    """Demonstrate JSON export."""
    print("\n" + "=" * 60)
    print("JSON Export Example")
    print("=" * 60)

    code = "def hello(): return 'world'"

    parser = TreeSitterParser()
    json_output = parser.parse_to_json(code, language="python", indent=2)

    print("\nJSON representation:")
    print(json_output[:500] + "..." if len(json_output) > 500 else json_output)


def performance_example():
    """Demonstrate performance benchmarking."""
    print("\n" + "=" * 60)
    print("Performance Benchmark Example")
    print("=" * 60)

    # Generate a moderately large file
    code = "\n".join([
        f"def function_{i}(x, y): return x + y + {i}"
        for i in range(200)
    ])

    parser = TreeSitterParser()
    stats = parser.benchmark_parse(code, language="python", iterations=10)

    print(f"\nBenchmark results (200 functions):")
    print(f"  Min:    {stats['min_ms']:.2f} ms")
    print(f"  Max:    {stats['max_ms']:.2f} ms")
    print(f"  Mean:   {stats['mean_ms']:.2f} ms")
    print(f"  Median: {stats['median_ms']:.2f} ms")


def main():
    """Run all examples."""
    try:
        basic_usage_example()
        javascript_example()
        detailed_analysis_example()
        json_export_example()
        performance_example()

        print("\n" + "=" * 60)
        print("All examples completed successfully!")
        print("=" * 60)

    except Exception as e:
        print(f"\nError running examples: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
