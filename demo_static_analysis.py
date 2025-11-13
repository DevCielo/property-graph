"""
Demonstration of Static Analysis Engine features.

This script shows how to use CFG, PDG, and Call Graph builders to analyze code.
"""

from property_graph_engine.graph import build_call_graph, build_cfg, build_pdg, visualize_graph
from property_graph_engine.parser import parse


def demo_control_flow_graph():
    """Demonstrate Control Flow Graph generation."""
    print("=" * 80)
    print("CONTROL FLOW GRAPH (CFG) DEMONSTRATION")
    print("=" * 80)

    code = """
def factorial(n):
    if n <= 1:
        return 1
    else:
        result = n * factorial(n - 1)
        return result

def process_list(items):
    results = []
    for item in items:
        if item > 0:
            results.append(item * 2)
    return results
"""

    print("\nCode being analyzed:")
    print(code)

    # Parse and build CFG
    ast = parse(code, language="python")
    cfg = build_cfg(ast, name="example_cfg")

    print(f"\n✓ CFG Built:")
    print(f"  Nodes: {len(cfg.nodes)}")
    print(f"  Edges: {len(cfg.edges)}")
    print(f"  Entry Node: {cfg.entry_node}")
    print(f"  Exit Node: {cfg.exit_node}")

    # Show node types
    from collections import Counter

    node_types = Counter(node.type.value for node in cfg.nodes.values())
    print(f"\n  Node Types:")
    for node_type, count in node_types.most_common():
        print(f"    {node_type}: {count}")

    # Generate visualization
    dot_output = visualize_graph(cfg, "output/cfg_example.dot")
    print(f"\n✓ Visualization saved to: output/cfg_example.dot")
    print(f"  DOT size: {len(dot_output)} characters")


def demo_program_dependence_graph():
    """Demonstrate Program Dependence Graph generation."""
    print("\n" + "=" * 80)
    print("PROGRAM DEPENDENCE GRAPH (PDG) DEMONSTRATION")
    print("=" * 80)

    code = """
def calculate_total(prices):
    total = 0
    tax_rate = 0.08
    for price in prices:
        subtotal = price * (1 + tax_rate)
        total = total + subtotal
    final_total = total
    return final_total
"""

    print("\nCode being analyzed:")
    print(code)

    # Parse and build PDG
    ast = parse(code, language="python")
    pdg = build_pdg(ast, name="example_pdg")

    print(f"\n✓ PDG Built:")
    print(f"  Nodes: {len(pdg.nodes)}")
    print(f"  Edges: {len(pdg.edges)}")

    # Show variable tracking
    print(f"\n  Variable Definitions:")
    for var_name, def_nodes in list(pdg.variable_defs.items())[:5]:
        print(f"    {var_name}: {len(def_nodes)} definition(s)")

    print(f"\n  Variable Uses:")
    for var_name, use_nodes in list(pdg.variable_uses.items())[:5]:
        print(f"    {var_name}: {len(use_nodes)} use(s)")

    # Show def-use chains
    chains = pdg.get_def_use_chains()
    print(f"\n  Def-Use Chains: {sum(len(v) for v in chains.values())} total")
    for var_name, chain_list in list(chains.items())[:3]:
        print(f"    {var_name}: {len(chain_list)} chain(s)")

    # Generate visualization
    dot_output = visualize_graph(pdg, "output/pdg_example.dot")
    print(f"\n✓ Visualization saved to: output/pdg_example.dot")
    print(f"  DOT size: {len(dot_output)} characters")


def demo_call_graph():
    """Demonstrate Call Graph generation."""
    print("\n" + "=" * 80)
    print("CALL GRAPH DEMONSTRATION")
    print("=" * 80)

    code = """
def main():
    data = read_data()
    validated = validate_data(data)
    result = process_data(validated)
    write_output(result)
    return result

def read_data():
    return [1, 2, 3, 4, 5]

def validate_data(data):
    return [x for x in data if x > 0]

def process_data(data):
    results = []
    for item in data:
        transformed = transform_item(item)
        results.append(transformed)
    return results

def transform_item(item):
    return item * 2

def write_output(data):
    print(data)
"""

    print("\nCode being analyzed:")
    print(code)

    # Parse and build Call Graph
    ast = parse(code, language="python")
    cg = build_call_graph(ast, name="example_cg")

    print(f"\n✓ Call Graph Built:")
    print(f"  Functions: {len(cg.functions)}")
    print(f"  Call Sites: {len(cg.call_sites)}")

    # Show all functions
    print(f"\n  Functions defined:")
    for func_name in sorted(cg.functions.keys()):
        func_node = cg.functions[func_name]
        is_async = func_node.metadata.get("is_async", False)
        async_marker = " [async]" if is_async else ""
        print(f"    - {func_name}{async_marker}")

    # Show call relationships
    print(f"\n  Call relationships:")
    for func_name in sorted(cg.functions.keys()):
        callees = cg.get_callees(func_name)
        if callees:
            print(f"    {func_name} → {callees}")

    # Generate visualization
    dot_output = visualize_graph(cg, "output/cg_example.dot")
    print(f"\n✓ Visualization saved to: output/cg_example.dot")
    print(f"  DOT size: {len(dot_output)} characters")


def demo_full_module_analysis():
    """Analyze the test module with 10+ functions."""
    print("\n" + "=" * 80)
    print("FULL MODULE ANALYSIS - test_analysis_module.py")
    print("=" * 80)

    # Read the test module
    with open("test_analysis_module.py", "r") as f:
        code = f.read()

    # Parse
    ast = parse(code, language="python")

    # Build all graphs
    cfg = build_cfg(ast, name="full_module_cfg")
    pdg = build_pdg(ast, name="full_module_pdg")
    cg = build_call_graph(ast, name="full_module_cg")

    print(f"\nModule Statistics:")
    print(f"  Functions found: {len(ast.get_all_function_names())}")
    print(f"  Classes found: {len(ast.get_all_class_names())}")

    print(f"\nCFG Statistics:")
    print(f"  Nodes: {len(cfg.nodes)}")
    print(f"  Edges: {len(cfg.edges)}")

    print(f"\nPDG Statistics:")
    print(f"  Nodes: {len(pdg.nodes)}")
    print(f"  Edges: {len(pdg.edges)}")
    print(f"  Variables tracked: {len(pdg.variable_defs)}")

    print(f"\nCall Graph Statistics:")
    print(f"  Functions: {len(cg.functions)}")
    print(f"  Call sites: {len(cg.call_sites)}")

    # List all functions
    print(f"\nFunctions:")
    for i, func_name in enumerate(sorted(cg.functions.keys()), 1):
        print(f"  {i:2d}. {func_name}")

    # Generate visualizations
    visualize_graph(cfg, "output/full_module_cfg.dot")
    visualize_graph(pdg, "output/full_module_pdg.dot")
    visualize_graph(cg, "output/full_module_cg.dot")

    print(f"\n✓ All visualizations saved to output/ directory")


def main():
    """Run all demonstrations."""
    import os

    # Create output directory
    os.makedirs("output", exist_ok=True)

    print("\n")
    print("╔" + "=" * 78 + "╗")
    print("║" + " " * 15 + "STATIC ANALYSIS ENGINE DEMONSTRATION" + " " * 27 + "║")
    print("╚" + "=" * 78 + "╝")

    try:
        demo_control_flow_graph()
        demo_program_dependence_graph()
        demo_call_graph()
        demo_full_module_analysis()

        print("\n" + "=" * 80)
        print("✓ ALL DEMONSTRATIONS COMPLETED SUCCESSFULLY")
        print("=" * 80)
        print("\nGenerated files:")
        print("  - output/cfg_example.dot")
        print("  - output/pdg_example.dot")
        print("  - output/cg_example.dot")
        print("  - output/full_module_cfg.dot")
        print("  - output/full_module_pdg.dot")
        print("  - output/full_module_cg.dot")
        print("\nTo visualize DOT files:")
        print("  dot -Tpng <file>.dot -o <file>.png")
        print("  dot -Tpdf <file>.dot -o <file>.pdf")

    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
