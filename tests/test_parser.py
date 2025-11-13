"""
Tests for the Tree-sitter parser.
"""

import json
import pytest

from property_graph_engine.ast.ast_node import NodeType
from property_graph_engine.parser.tree_sitter_parser import ParseError, TreeSitterParser, parse


class TestPythonParsing:
    """Tests for Python code parsing."""

    def test_simple_function(self):
        """Test parsing a simple Python function."""
        code = """
def hello(name):
    return f"Hello, {name}"
"""
        ast = parse(code, language="python")

        assert ast.type == NodeType.MODULE
        functions = ast.get_all_function_names()
        assert "hello" in functions

    def test_class_definition(self):
        """Test parsing a Python class."""
        code = """
class Person:
    def __init__(self, name):
        self.name = name

    def greet(self):
        return f"Hello, I'm {self.name}"
"""
        ast = parse(code, language="python")

        classes = ast.get_all_class_names()
        assert "Person" in classes

        functions = ast.get_all_function_names()
        assert "__init__" in functions
        assert "greet" in functions

    def test_imports(self):
        """Test parsing Python imports."""
        code = """
import os
from pathlib import Path
from typing import List, Dict
"""
        ast = parse(code, language="python")

        imports = ast.get_imports()
        assert len(imports) >= 2  # At least import and import_from

    def test_async_function(self):
        """Test parsing async Python function."""
        code = """
async def fetch_data():
    return await get_data()
"""
        ast = parse(code, language="python")

        functions = ast.find_nodes_by_type(NodeType.FUNCTION)
        assert len(functions) > 0
        # Check metadata for async flag
        for func in functions:
            if func.name == "fetch_data":
                assert func.metadata.get("is_async", False)

    def test_function_with_type_annotations(self):
        """Test parsing function with type annotations."""
        code = """
def add(x: int, y: int) -> int:
    return x + y
"""
        ast = parse(code, language="python")

        functions = ast.find_nodes_by_type(NodeType.FUNCTION)
        assert len(functions) > 0

        for func in functions:
            if func.name == "add":
                assert "parameters" in func.metadata

    def test_docstring_extraction(self):
        """Test extracting docstrings."""
        code = '''
def documented():
    """This is a docstring."""
    pass
'''
        ast = parse(code, language="python")

        functions = ast.find_nodes_by_type(NodeType.FUNCTION)
        for func in functions:
            if func.name == "documented":
                docstring = func.metadata.get("docstring")
                assert docstring is not None
                assert "docstring" in docstring

    def test_nested_functions(self):
        """Test parsing nested functions."""
        code = """
def outer():
    def inner():
        return 42
    return inner()
"""
        ast = parse(code, language="python")

        functions = ast.get_all_function_names()
        assert "outer" in functions
        assert "inner" in functions


class TestJavaScriptParsing:
    """Tests for JavaScript code parsing."""

    def test_function_declaration(self):
        """Test parsing JavaScript function declaration."""
        code = """
function greet(name) {
    return `Hello, ${name}`;
}
"""
        ast = parse(code, language="javascript")

        assert ast.type == NodeType.MODULE
        functions = ast.get_all_function_names()
        assert "greet" in functions

    def test_arrow_function(self):
        """Test parsing arrow functions."""
        code = """
const add = (x, y) => x + y;
const square = x => x * x;
"""
        ast = parse(code, language="javascript")

        # Arrow functions should be detected
        functions = ast.find_nodes_by_type(NodeType.FUNCTION)
        assert len(functions) >= 2

    def test_class_declaration(self):
        """Test parsing JavaScript class."""
        code = """
class Person {
    constructor(name) {
        this.name = name;
    }

    greet() {
        return `Hello, I'm ${this.name}`;
    }
}
"""
        ast = parse(code, language="javascript")

        classes = ast.get_all_class_names()
        assert "Person" in classes

        methods = ast.find_nodes_by_type(NodeType.METHOD)
        method_names = [m.name for m in methods if m.name]
        assert "constructor" in method_names
        assert "greet" in method_names

    def test_imports_exports(self):
        """Test parsing ES6 imports/exports."""
        code = """
import React from 'react';
import { useState, useEffect } from 'react';
export default App;
"""
        ast = parse(code, language="javascript")

        imports = ast.find_nodes_by_type(NodeType.IMPORT)
        assert len(imports) >= 1

    def test_async_function_js(self):
        """Test parsing async JavaScript function."""
        code = """
async function fetchData() {
    return await fetch('/api/data');
}
"""
        ast = parse(code, language="javascript")

        functions = ast.find_nodes_by_type(NodeType.FUNCTION)
        assert len(functions) > 0


class TestTypeScriptParsing:
    """Tests for TypeScript code parsing."""

    def test_typed_function(self):
        """Test parsing TypeScript function with types."""
        code = """
function add(x: number, y: number): number {
    return x + y;
}
"""
        ast = parse(code, language="typescript")

        functions = ast.get_all_function_names()
        assert "add" in functions

    def test_interface(self):
        """Test parsing TypeScript interface."""
        code = """
interface User {
    name: string;
    age: number;
}
"""
        ast = parse(code, language="typescript")
        # Interfaces might not be classified as classes in all parsers
        # Just ensure it parses without error
        assert ast.type == NodeType.MODULE

    def test_generic_function(self):
        """Test parsing generic TypeScript function."""
        code = """
function identity<T>(arg: T): T {
    return arg;
}
"""
        ast = parse(code, language="typescript")

        functions = ast.get_all_function_names()
        assert "identity" in functions


class TestParserAPI:
    """Tests for the parser API."""

    def test_parse_with_language_string(self):
        """Test parsing with language as string."""
        code = "def foo(): pass"
        ast = parse(code, language="python")
        assert ast.type == NodeType.MODULE

    def test_parse_bytes(self):
        """Test parsing bytes input."""
        code = b"def foo(): pass"
        ast = parse(code, language="python")
        assert ast.type == NodeType.MODULE

    def test_parse_invalid_language(self):
        """Test parsing with invalid language."""
        with pytest.raises(ValueError):
            parse("code", language="invalid")

    def test_parse_without_language_or_file(self):
        """Test parsing without language or file path."""
        parser = TreeSitterParser()
        with pytest.raises(ParseError):
            parser.parse("code")

    def test_to_json(self):
        """Test converting AST to JSON."""
        code = "def foo(): pass"
        ast = parse(code, language="python")

        json_str = json.dumps(ast.to_dict())
        assert json_str
        assert "module" in json_str

        # Verify it's valid JSON
        data = json.loads(json_str)
        assert data["type"] == "module"

    def test_parse_to_json_direct(self):
        """Test parse_to_json method."""
        parser = TreeSitterParser()
        code = "def foo(): pass"

        json_str = parser.parse_to_json(code, language="python")
        data = json.loads(json_str)
        assert data["type"] == "module"


class TestASTNodeMethods:
    """Tests for AST node utility methods."""

    def test_find_nodes_by_type(self):
        """Test finding nodes by type."""
        code = """
def foo():
    pass

def bar():
    pass

class Baz:
    pass
"""
        ast = parse(code, language="python")

        functions = ast.find_nodes_by_type(NodeType.FUNCTION)
        assert len(functions) >= 2

        classes = ast.find_nodes_by_type(NodeType.CLASS)
        assert len(classes) >= 1

    def test_find_node_by_name(self):
        """Test finding node by name."""
        code = """
def target_function():
    pass

def other_function():
    pass
"""
        ast = parse(code, language="python")

        node = ast.find_node_by_name("target_function")
        assert node is not None
        assert node.name == "target_function"

    def test_get_all_function_names(self):
        """Test getting all function names."""
        code = """
def func1():
    pass

def func2():
    pass
"""
        ast = parse(code, language="python")

        names = ast.get_all_function_names()
        assert "func1" in names
        assert "func2" in names

    def test_get_all_class_names(self):
        """Test getting all class names."""
        code = """
class Foo:
    pass

class Bar:
    pass
"""
        ast = parse(code, language="python")

        names = ast.get_all_class_names()
        assert "Foo" in names
        assert "Bar" in names


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_empty_code(self):
        """Test parsing empty code."""
        code = ""
        ast = parse(code, language="python")
        assert ast.type == NodeType.MODULE

    def test_syntax_error_code(self):
        """Test parsing code with syntax errors."""
        code = "def foo( invalid syntax"
        # Should not raise exception, but may have error flag
        ast = parse(code, language="python")
        assert ast is not None

    def test_large_file_parsing(self):
        """Test parsing a large file."""
        # Generate a large Python file
        code = "\n".join([f"def func_{i}(): pass" for i in range(100)])
        ast = parse(code, language="python")

        functions = ast.get_all_function_names()
        assert len(functions) == 100

    def test_unicode_content(self):
        """Test parsing code with unicode characters."""
        code = '''
def hello():
    return "你好世界 🌍"
'''
        ast = parse(code, language="python")
        assert ast.type == NodeType.MODULE

    def test_multiline_strings(self):
        """Test parsing multiline strings."""
        code = '''
def get_text():
    return """
    This is a
    multiline string
    """
'''
        ast = parse(code, language="python")
        functions = ast.get_all_function_names()
        assert "get_text" in functions


class TestSourceLocation:
    """Tests for source location tracking."""

    def test_location_tracking(self):
        """Test that source locations are tracked correctly."""
        code = "def foo():\n    pass"
        ast = parse(code, language="python")

        functions = ast.find_nodes_by_type(NodeType.FUNCTION)
        assert len(functions) > 0

        func = functions[0]
        assert func.location is not None
        assert func.location.start_line >= 1
        assert func.location.end_line >= func.location.start_line
