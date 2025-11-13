#!/usr/bin/env python3
"""
Debug script to inspect AST structure.
"""

from property_graph_engine.parser.tree_sitter_parser import TreeSitterParser

def print_ast_node(node, indent=0):
    """Recursively print AST structure."""
    prefix = "  " * indent
    print(f"{prefix}Type: {node.type}")
    print(f"{prefix}Name: {node.name}")
    if node.location:
        print(f"{prefix}Location: {node.location.start_line}-{node.location.end_line}")
    print(f"{prefix}Metadata: {node.metadata}")
    print(f"{prefix}Children: {len(node.children)}")
    print()

    # Recurse for first few children only
    if indent < 3:
        for i, child in enumerate(node.children[:3]):
            print(f"{prefix}Child {i}:")
            print_ast_node(child, indent + 1)

def main():
    parser = TreeSitterParser()

    # Parse a simple Python function
    code = """
def hello(name):
    return f"Hello, {name}"

class Calculator:
    def add(self, a, b):
        return a + b
"""

    print("Parsing Python code:")
    print(code)
    print("\n" + "=" * 80)

    result = parser.parse(code, language="python")

    print(f"\nParse result type: {type(result)}")
    print(f"Has root: {hasattr(result, 'root')}")
    print(f"Has tree: {hasattr(result, 'tree')}")

    # The parser returns ASTNode directly
    print("\nAST Structure:")
    print_ast_node(result)

    # Try to find functions manually
    print("\n" + "=" * 80)
    print("Looking for function definitions...")

    def find_functions(node, depth=0):
        """Find all function definitions."""
        from property_graph_engine.ast.ast_node import NodeType

        if node.type in [NodeType.FUNCTION, NodeType.METHOD]:
            print(f"Found function at depth {depth}:")
            print(f"  Type: {node.type}")
            print(f"  Name: {node.name}")
            print(f"  Metadata: {node.metadata}")
            print()

        for child in node.children:
            find_functions(child, depth + 1)

    # The parser returns ASTNode directly
    find_functions(result)

if __name__ == "__main__":
    main()
