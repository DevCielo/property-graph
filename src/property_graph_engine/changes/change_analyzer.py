"""
Change impact analysis.

This module analyzes AST changes to identify affected functions/classes
and calculate transitive impact scope.
"""

from typing import Any, Dict, List, Optional, Set, Tuple

from property_graph_engine.ast.ast_node import ASTNode, NodeType
from property_graph_engine.changes.changeset import (
    ChangeType,
    ClassChange,
    FunctionChange,
)


class ChangeAnalyzer:
    """
    Analyzer for determining change impact.

    Identifies which functions/classes changed and calculates
    the scope of impact including dependent code.
    """

    def __init__(self):
        """Initialize change analyzer."""
        self._function_signatures: Dict[str, str] = {}
        self._call_graph: Dict[str, Set[str]] = {}  # caller -> callees

    def analyze_function_changes(
        self,
        old_ast: Optional[Any],
        new_ast: Optional[Any],
        file_path: str,
        changed_line_ranges: Optional[List[Tuple[int, int]]] = None,
    ) -> List[FunctionChange]:
        """
        Analyze changes to functions in a file.

        Args:
            old_ast: Old AST (None if file is new)
            new_ast: New AST (None if file was deleted)
            file_path: Path to the file
            changed_line_ranges: Line ranges that changed (None for all)

        Returns:
            List of FunctionChange objects
        """
        changes = []

        # Extract functions from old and new ASTs
        old_functions = self._extract_functions(old_ast) if old_ast else {}
        new_functions = self._extract_functions(new_ast) if new_ast else {}

        # Find deleted functions
        for func_name, func_node in old_functions.items():
            if func_name not in new_functions:
                function_id = f"{file_path}::{func_name}"
                changes.append(
                    FunctionChange(
                        function_id=function_id,
                        name=func_name,
                        file_path=file_path,
                        change_type=ChangeType.DELETED,
                        old_signature=self._get_function_signature(func_node),
                    )
                )

        # Find added and modified functions
        for func_name, new_func_node in new_functions.items():
            function_id = f"{file_path}::{func_name}"
            new_signature = self._get_function_signature(new_func_node)

            if func_name not in old_functions:
                # New function
                start_line = new_func_node.location.start_line if new_func_node.location else None
                end_line = new_func_node.location.end_line if new_func_node.location else None
                changes.append(
                    FunctionChange(
                        function_id=function_id,
                        name=func_name,
                        file_path=file_path,
                        change_type=ChangeType.ADDED,
                        new_signature=new_signature,
                        start_line=start_line,
                        end_line=end_line,
                    )
                )
            else:
                # Potentially modified function
                old_func_node = old_functions[func_name]
                old_signature = self._get_function_signature(old_func_node)

                # Check if function is in changed line ranges
                if changed_line_ranges:
                    func_changed = self._is_function_in_changed_ranges(
                        new_func_node, changed_line_ranges
                    )
                else:
                    func_changed = True  # Assume changed if no line info

                if func_changed or old_signature != new_signature:
                    signature_changed = old_signature != new_signature
                    start_line = new_func_node.location.start_line if new_func_node.location else None
                    end_line = new_func_node.location.end_line if new_func_node.location else None
                    changes.append(
                        FunctionChange(
                            function_id=function_id,
                            name=func_name,
                            file_path=file_path,
                            change_type=ChangeType.MODIFIED,
                            old_signature=old_signature,
                            new_signature=new_signature,
                            signature_changed=signature_changed,
                            start_line=start_line,
                            end_line=end_line,
                        )
                    )

        return changes

    def analyze_class_changes(
        self,
        old_ast: Optional[Any],
        new_ast: Optional[Any],
        file_path: str,
    ) -> List[ClassChange]:
        """
        Analyze changes to classes in a file.

        Args:
            old_ast: Old AST
            new_ast: New AST
            file_path: Path to the file

        Returns:
            List of ClassChange objects
        """
        changes = []

        # Extract classes
        old_classes = self._extract_classes(old_ast) if old_ast else {}
        new_classes = self._extract_classes(new_ast) if new_ast else {}

        # Find deleted classes
        for class_name, class_node in old_classes.items():
            if class_name not in new_classes:
                class_id = f"{file_path}::{class_name}"
                changes.append(
                    ClassChange(
                        class_id=class_id,
                        name=class_name,
                        file_path=file_path,
                        change_type=ChangeType.DELETED,
                    )
                )

        # Find added and modified classes
        for class_name, new_class_node in new_classes.items():
            class_id = f"{file_path}::{class_name}"

            if class_name not in old_classes:
                # New class
                changes.append(
                    ClassChange(
                        class_id=class_id,
                        name=class_name,
                        file_path=file_path,
                        change_type=ChangeType.ADDED,
                    )
                )
            else:
                # Potentially modified class
                old_class_node = old_classes[class_name]

                # Compare methods
                old_methods = self._extract_class_methods(old_class_node)
                new_methods = self._extract_class_methods(new_class_node)

                added = list(set(new_methods.keys()) - set(old_methods.keys()))
                deleted = list(set(old_methods.keys()) - set(new_methods.keys()))
                modified = [
                    m
                    for m in set(old_methods.keys()) & set(new_methods.keys())
                    if old_methods[m] != new_methods[m]
                ]

                if added or deleted or modified:
                    changes.append(
                        ClassChange(
                            class_id=class_id,
                            name=class_name,
                            file_path=file_path,
                            change_type=ChangeType.MODIFIED,
                            added_methods=added,
                            deleted_methods=deleted,
                            modified_methods=modified,
                        )
                    )

        return changes

    def calculate_impact_scope(
        self,
        affected_functions: List[FunctionChange],
        call_graph: Optional[Dict[str, Set[str]]] = None,
    ) -> Set[str]:
        """
        Calculate transitive impact scope.

        Finds all functions that may be affected by the changes,
        including callers of modified functions.

        Args:
            affected_functions: Functions that were directly changed
            call_graph: Reverse call graph (callee -> callers)

        Returns:
            Set of function IDs in the impact scope
        """
        impact_scope = set()

        # Add directly affected functions
        for func_change in affected_functions:
            impact_scope.add(func_change.function_id)

        # If we have a call graph, add callers
        if call_graph:
            # Find callers of modified functions
            worklist = list(impact_scope)
            visited = set()

            while worklist:
                func_id = worklist.pop()
                if func_id in visited:
                    continue
                visited.add(func_id)

                # Add all callers
                callers = call_graph.get(func_id, set())
                for caller in callers:
                    if caller not in impact_scope:
                        impact_scope.add(caller)
                        worklist.append(caller)

        return impact_scope

    def _extract_functions(self, ast: Any) -> Dict[str, ASTNode]:
        """
        Extract functions from AST.

        Args:
            ast: AST to extract from

        Returns:
            Dictionary mapping function names to AST nodes
        """
        functions = {}

        # Handle null AST case early
        if ast is None:
            return functions

        # The parser returns ASTNode directly - it IS the root
        if isinstance(ast, ASTNode):
            # Walk AST to find function definitions
            self._walk_ast_for_functions(ast, functions)

        return functions

    def _walk_ast_for_functions(self, node: ASTNode, functions: Dict[str, ASTNode]):
        """Walk AST to find function definitions."""
        if node.type in [NodeType.FUNCTION, NodeType.METHOD]:
            func_name = node.name or node.metadata.get("name")
            if func_name:
                functions[func_name] = node

        # Recurse into children
        for child in node.children:
            self._walk_ast_for_functions(child, functions)

    def _extract_classes(self, ast: Any) -> Dict[str, ASTNode]:
        """Extract classes from AST."""
        classes = {}

        if ast is None:
            return classes

        # The parser returns ASTNode directly - it IS the root
        if isinstance(ast, ASTNode):
            self._walk_ast_for_classes(ast, classes)

        return classes

    def _walk_ast_for_classes(self, node: ASTNode, classes: Dict[str, ASTNode]):
        """Walk AST to find class definitions."""
        if node.type == NodeType.CLASS:
            class_name = node.name or node.metadata.get("name")
            if class_name:
                classes[class_name] = node

        for child in node.children:
            self._walk_ast_for_classes(child, classes)

    def _extract_class_methods(self, class_node: ASTNode) -> Dict[str, str]:
        """Extract methods from a class node."""
        methods = {}

        def walk_for_methods(node):
            """Walk to find methods (including nested in blocks)."""
            if node.type in [NodeType.FUNCTION, NodeType.METHOD]:
                method_name = node.name or node.metadata.get("name")
                if method_name:
                    # Use signature as value for comparison
                    methods[method_name] = self._get_function_signature(node)

            # Recurse into children
            for child in node.children:
                walk_for_methods(child)

        # Walk the class node to find all methods
        walk_for_methods(class_node)

        return methods

    def _get_function_signature(self, func_node: ASTNode) -> str:
        """
        Get function signature including return type if available.

        Args:
            func_node: Function AST node

        Returns:
            Function signature string with return type
        """
        name = func_node.name or func_node.metadata.get("name", "")
        params = func_node.metadata.get("parameters", [])
        return_type = func_node.metadata.get("return_type")

        if isinstance(params, list):
            param_str = ", ".join(str(p) for p in params)
        else:
            param_str = str(params)

        # Include return type in signature if available
        if return_type:
            return f"{name}({param_str}) -> {return_type}"
        return f"{name}({param_str})"

    def _is_function_in_changed_ranges(
        self, func_node: ASTNode, changed_ranges: List[Tuple[int, int]]
    ) -> bool:
        """Check if function overlaps with changed line ranges."""
        if not func_node.location:
            return True  # Assume changed if no line info

        func_start = func_node.location.start_line
        func_end = func_node.location.end_line

        if func_start is None or func_end is None:
            return True  # Assume changed if no line info

        for range_start, range_end in changed_ranges:
            # Check for overlap
            if not (func_end < range_start or func_start > range_end):
                return True

        return False
