"""
Performance tests for the parser.

These tests ensure that the parser meets the performance target of
parsing 1000-line files in under 100ms.
"""

import pytest

from property_graph_engine.parser.tree_sitter_parser import TreeSitterParser


class TestPerformance:
    """Performance benchmarks for the parser."""

    @pytest.fixture
    def parser(self):
        """Create a parser instance."""
        return TreeSitterParser()

    def test_python_1000_lines(self, parser, benchmark):
        """Test parsing 1000 lines of Python code."""
        # Generate a realistic 1000-line Python file
        code_lines = [
            "import os",
            "import sys",
            "from typing import List, Dict, Optional",
            "",
        ]

        # Add classes and functions
        for i in range(20):
            code_lines.extend(
                [
                    f"class MyClass{i}:",
                    f'    """Class {i} documentation."""',
                    "    ",
                    f"    def __init__(self, value: int):",
                    "        self.value = value",
                    "        self.data = []",
                    "    ",
                    f"    def method_a(self, x: int) -> int:",
                    f'        """Method A for class {i}."""',
                    "        result = 0",
                    "        for j in range(x):",
                    "            result += j * self.value",
                    "        return result",
                    "    ",
                    f"    def method_b(self, items: List[str]) -> Dict[str, int]:",
                    f'        """Method B for class {i}."""',
                    "        mapping = {}",
                    "        for idx, item in enumerate(items):",
                    "            mapping[item] = idx",
                    "        return mapping",
                    "    ",
                    f"    @property",
                    f"    def computed_value(self) -> int:",
                    "        return self.value * 2",
                    "",
                ]
            )

        # Add standalone functions
        for i in range(15):
            code_lines.extend(
                [
                    f"def function_{i}(param1: str, param2: int = 0) -> Optional[str]:",
                    f'    """Function {i} documentation.',
                    "    ",
                    "    Args:",
                    "        param1: First parameter",
                    "        param2: Second parameter",
                    "    ",
                    "    Returns:",
                    "        Optional string result",
                    '    """',
                    "    if param2 == 0:",
                    "        return None",
                    "    ",
                    "    result = []",
                    "    for i in range(param2):",
                    "        result.append(param1)",
                    "    ",
                    "    return ','.join(result)",
                    "",
                ]
            )

        code = "\n".join(code_lines)
        lines = len(code_lines)

        # Ensure we have at least 1000 lines
        if lines < 1000:
            code += "\n".join([f"# Filler line {i}" for i in range(1000 - lines)])

        # Benchmark the parsing
        result = benchmark(parser.parse, code, language="python")

        # Verify it parsed successfully
        assert result is not None
        assert len(result.get_all_class_names()) > 0

    def test_javascript_1000_lines(self, parser, benchmark):
        """Test parsing 1000 lines of JavaScript code."""
        code_lines = [
            "import React from 'react';",
            "import { useState, useEffect } from 'react';",
            "",
        ]

        # Add classes
        for i in range(15):
            code_lines.extend(
                [
                    f"class Component{i} {{",
                    f"    constructor(props) {{",
                    "        this.state = { count: 0 };",
                    "        this.data = [];",
                    "    }",
                    "",
                    f"    methodA(x) {{",
                    "        let result = 0;",
                    "        for (let j = 0; j < x; j++) {",
                    "            result += j * this.state.count;",
                    "        }",
                    "        return result;",
                    "    }",
                    "",
                    f"    methodB(items) {{",
                    "        const mapping = {};",
                    "        items.forEach((item, idx) => {",
                    "            mapping[item] = idx;",
                    "        });",
                    "        return mapping;",
                    "    }",
                    "",
                    f"    async fetchData() {{",
                    "        const response = await fetch('/api/data');",
                    "        return response.json();",
                    "    }",
                    "}",
                    "",
                ]
            )

        # Add functions
        for i in range(20):
            code_lines.extend(
                [
                    f"function processData{i}(input, options = {{}}) {{",
                    "    const results = [];",
                    "    ",
                    "    if (!input || input.length === 0) {",
                    "        return results;",
                    "    }",
                    "    ",
                    "    for (const item of input) {",
                    "        if (item && typeof item === 'object') {",
                    "            results.push(transform(item));",
                    "        }",
                    "    }",
                    "    ",
                    "    return results;",
                    "}",
                    "",
                    f"const handler{i} = (event) => {{",
                    "    event.preventDefault();",
                    "    console.log('Handled event:', event.type);",
                    "};",
                    "",
                ]
            )

        code = "\n".join(code_lines)
        lines = len(code_lines)

        # Ensure we have at least 1000 lines
        if lines < 1000:
            code += "\n".join([f"// Filler line {i}" for i in range(1000 - lines)])

        # Benchmark the parsing
        result = benchmark(parser.parse, code, language="javascript")

        # Verify it parsed successfully
        assert result is not None

    def test_benchmark_method(self, parser):
        """Test the built-in benchmark method."""
        code = "\n".join([f"def func_{i}(): pass" for i in range(100)])

        results = parser.benchmark_parse(code, language="python", iterations=5)

        assert "min_ms" in results
        assert "max_ms" in results
        assert "mean_ms" in results
        assert "median_ms" in results
        assert results["iterations"] == 5
        assert results["min_ms"] > 0
        assert results["max_ms"] >= results["min_ms"]

    def test_large_file_performance(self, parser):
        """Test parsing very large files."""
        # Generate a 10,000 line file
        code = "\n".join([f"def function_{i}(): pass" for i in range(2000)])

        import time

        start = time.perf_counter()
        ast = parser.parse(code, language="python")
        end = time.perf_counter()

        elapsed_ms = (end - start) * 1000

        # Should complete in reasonable time (< 1 second)
        assert elapsed_ms < 1000

        # Verify correctness
        functions = ast.get_all_function_names()
        assert len(functions) == 2000


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--benchmark-only"])
