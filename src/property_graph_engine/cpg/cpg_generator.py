"""
CPG Generator - Orchestrates the complete Code Property Graph generation pipeline.

This module scans directories, parses files, runs static analysis, and builds
a unified CPG with cross-file references.
"""

import time
from pathlib import Path
from typing import Dict, List, Optional, Set

from property_graph_engine.ast.ast_node import ASTNode
from property_graph_engine.cpg.code_property_graph import CodePropertyGraph
from property_graph_engine.cpg.cpg_schema import (
    CPGEdgeType,
    CPGNodeType,
    NodeProperty,
)
from property_graph_engine.graph import build_call_graph, build_cfg, build_pdg
from property_graph_engine.parser import TreeSitterParser
from property_graph_engine.parser.language_loader import SupportedLanguage


class CPGGenerator:
    """
    Generates Code Property Graphs from source code directories.

    This class orchestrates the entire CPG generation pipeline:
    1. File discovery
    2. Parsing
    3. Static analysis
    4. Graph merging
    5. Cross-file reference resolution
    """

    def __init__(self):
        """Initialize the CPG generator."""
        self.parser = TreeSitterParser()
        self._stats = {
            "files_scanned": 0,
            "files_parsed": 0,
            "files_failed": 0,
            "total_lines": 0,
            "parse_time": 0.0,
            "analysis_time": 0.0,
            "total_time": 0.0,
        }

    def generate(
        self,
        directory: str,
        languages: Optional[List[str]] = None,
        exclude_patterns: Optional[List[str]] = None,
        max_file_size: int = 1024 * 1024,  # 1MB default
        verbose: bool = False,
    ) -> CodePropertyGraph:
        """
        Generate a Code Property Graph from a directory.

        Args:
            directory: Path to the directory to analyze
            languages: List of languages to include (default: ["python", "javascript", "typescript"])
            exclude_patterns: Patterns to exclude (e.g., ["test_*", "*_test.py"])
            max_file_size: Maximum file size in bytes
            verbose: Print progress messages

        Returns:
            The generated Code Property Graph
        """
        start_time = time.time()

        if languages is None:
            languages = ["python", "javascript", "typescript"]

        if exclude_patterns is None:
            exclude_patterns = ["__pycache__", "node_modules", ".git", "*.pyc"]

        # Initialize CPG
        cpg = CodePropertyGraph(name=f"CPG_{Path(directory).name}")

        # Step 1: Discover source files
        if verbose:
            print(f"Scanning directory: {directory}")

        source_files = self._discover_files(
            directory, languages, exclude_patterns, max_file_size
        )

        if verbose:
            print(f"Found {len(source_files)} source files")

        # Step 2: Process each file
        file_data = {}  # file_path -> (ast, file_node_id)

        for i, file_path in enumerate(source_files, 1):
            if verbose and i % 10 == 0:
                print(f"  Processing {i}/{len(source_files)}: {file_path.name}")

            try:
                ast, file_node_id = self._process_file(file_path, cpg)
                if ast and file_node_id:
                    file_data[str(file_path)] = (ast, file_node_id)
                    self._stats["files_parsed"] += 1
            except Exception as e:
                if verbose:
                    print(f"  Error processing {file_path}: {e}")
                self._stats["files_failed"] += 1

        # Step 3: Resolve cross-file references
        if verbose:
            print(f"\nResolving cross-file references...")

        self._resolve_cross_file_references(cpg, file_data)

        # Step 4: Finalize statistics
        self._stats["total_time"] = time.time() - start_time

        if verbose:
            self._print_statistics(cpg)

        return cpg

    def _discover_files(
        self,
        directory: str,
        languages: List[str],
        exclude_patterns: List[str],
        max_file_size: int,
    ) -> List[Path]:
        """
        Discover source files in a directory.

        Args:
            directory: Directory to scan
            languages: Languages to include
            exclude_patterns: Patterns to exclude
            max_file_size: Maximum file size

        Returns:
            List of file paths
        """
        dir_path = Path(directory)
        if not dir_path.exists():
            raise FileNotFoundError(f"Directory not found: {directory}")

        # Map languages to file extensions
        extension_map = {
            "python": [".py", ".pyw"],
            "javascript": [".js", ".mjs", ".cjs"],
            "typescript": [".ts"],
            "tsx": [".tsx"],
        }

        valid_extensions = set()
        for lang in languages:
            if lang in extension_map:
                valid_extensions.update(extension_map[lang])

        source_files = []

        for file_path in dir_path.rglob("*"):
            # Skip if not a file
            if not file_path.is_file():
                continue

            # Skip if too large
            if file_path.stat().st_size > max_file_size:
                continue

            # Skip if matches exclude pattern
            if any(
                file_path.match(pattern) or pattern in str(file_path)
                for pattern in exclude_patterns
            ):
                continue

            # Include if has valid extension
            if file_path.suffix in valid_extensions:
                source_files.append(file_path)
                self._stats["files_scanned"] += 1

        return sorted(source_files)

    def _process_file(self, file_path: Path, cpg: CodePropertyGraph) -> tuple:
        """
        Process a single file: parse and analyze.

        Args:
            file_path: Path to the file
            cpg: Code Property Graph to add to

        Returns:
            Tuple of (AST, file_node_id)
        """
        # Parse the file
        parse_start = time.time()
        try:
            ast = self.parser.parse_file(file_path)
        except Exception as e:
            return None, None

        self._stats["parse_time"] += time.time() - parse_start

        # Count lines
        try:
            with open(file_path, "r") as f:
                self._stats["total_lines"] += len(f.readlines())
        except:
            pass

        # Create file node in CPG
        file_node_id = cpg.add_node(
            CPGNodeType.FILE,
            {
                NodeProperty.FILE_PATH: str(file_path),
                NodeProperty.NAME: file_path.name,
            },
        )

        # Add AST nodes to CPG
        analysis_start = time.time()
        self._add_ast_to_cpg(ast, cpg, file_node_id, str(file_path))

        # Build and add call graph
        try:
            call_graph = build_call_graph(ast)
            self._add_call_graph_to_cpg(call_graph, cpg, file_node_id, str(file_path))
        except:
            pass

        # Build and add PDG for data flow
        try:
            pdg = build_pdg(ast)
            self._add_pdg_to_cpg(pdg, cpg, file_node_id)
        except:
            pass

        self._stats["analysis_time"] += time.time() - analysis_start

        return ast, file_node_id

    def _add_ast_to_cpg(
        self, ast: ASTNode, cpg: CodePropertyGraph, file_node_id: str, file_path: str
    ):
        """Add AST nodes to the CPG."""
        from property_graph_engine.ast.ast_node import NodeType as ASTNodeType

        # Add functions
        for func_node in ast.find_nodes_by_type(ASTNodeType.FUNCTION):
            if func_node.name:
                func_id = cpg.add_node(
                    CPGNodeType.FUNCTION,
                    {
                        NodeProperty.NAME: func_node.name,
                        NodeProperty.FILE_PATH: file_path,
                        NodeProperty.IS_ASYNC: func_node.metadata.get("is_async", False),
                        NodeProperty.PARAMETERS: func_node.metadata.get("parameters", []),
                        NodeProperty.DOCSTRING: func_node.metadata.get("docstring"),
                    },
                )
                cpg.add_edge(file_node_id, func_id, CPGEdgeType.CONTAINS)

        # Add methods
        for method_node in ast.find_nodes_by_type(ASTNodeType.METHOD):
            if method_node.name:
                func_id = cpg.add_node(
                    CPGNodeType.METHOD,
                    {
                        NodeProperty.NAME: method_node.name,
                        NodeProperty.FILE_PATH: file_path,
                        NodeProperty.IS_ASYNC: method_node.metadata.get("is_async", False),
                        NodeProperty.PARAMETERS: method_node.metadata.get("parameters", []),
                    },
                )
                cpg.add_edge(file_node_id, func_id, CPGEdgeType.CONTAINS)

        # Add classes
        for class_node in ast.find_nodes_by_type(ASTNodeType.CLASS):
            if class_node.name:
                class_id = cpg.add_node(
                    CPGNodeType.CLASS,
                    {
                        NodeProperty.NAME: class_node.name,
                        NodeProperty.FILE_PATH: file_path,
                        NodeProperty.DOCSTRING: class_node.metadata.get("docstring"),
                    },
                )
                cpg.add_edge(file_node_id, class_id, CPGEdgeType.CONTAINS)

        # Add imports
        for import_node in ast.get_imports():
            import_id = cpg.add_node(
                CPGNodeType.IMPORT,
                {
                    NodeProperty.FILE_PATH: file_path,
                    "imports": import_node.metadata.get("imports", []),
                },
            )
            cpg.add_edge(file_node_id, import_id, CPGEdgeType.CONTAINS)

    def _add_call_graph_to_cpg(
        self, call_graph, cpg: CodePropertyGraph, file_node_id: str, file_path: str
    ):
        """Add call graph information to CPG."""
        # Add call edges
        for func_name, func_node in call_graph.functions.items():
            caller_id = cpg.get_function_node(func_name, file_path)
            if not caller_id:
                continue

            # Get callees
            callees = call_graph.get_callees(func_name)
            for callee_name in callees:
                # Try to find callee in same file first
                callee_id = cpg.get_function_node(callee_name, file_path)
                if callee_id:
                    cpg.add_edge(caller_id, callee_id, CPGEdgeType.CALLS)
                # Otherwise, we'll resolve it later in cross-file resolution

    def _add_pdg_to_cpg(self, pdg, cpg: CodePropertyGraph, file_node_id: str):
        """Add PDG data flow information to CPG."""
        # Add def-use edges
        chains = pdg.get_def_use_chains()
        for var_name, pairs in chains.items():
            for def_node, use_node in pairs:
                # Create variable def/use nodes and edges
                # This is simplified - you could add more detail
                pass

    def _resolve_cross_file_references(
        self, cpg: CodePropertyGraph, file_data: Dict[str, tuple]
    ):
        """
        Resolve cross-file function calls and imports.

        Args:
            cpg: The Code Property Graph
            file_data: Dictionary mapping file paths to (AST, file_node_id)
        """
        # Build a global function registry
        function_registry = {}  # func_name -> [node_ids]
        for node_id in cpg.get_nodes_by_type(CPGNodeType.FUNCTION):
            node = cpg.get_node(node_id)
            if node and node.get(NodeProperty.NAME):
                func_name = node[NodeProperty.NAME]
                if func_name not in function_registry:
                    function_registry[func_name] = []
                function_registry[func_name].append(node_id)

        # Find all call sites and try to resolve them
        for node_id in cpg.get_nodes_by_type(CPGNodeType.FUNCTION):
            node = cpg.get_node(node_id)
            if not node:
                continue

            # Get functions this function might call
            successors = cpg.get_successors(node_id)

            # TODO: Add more sophisticated cross-file resolution
            # For now, we rely on same-file resolution

    def get_statistics(self) -> Dict:
        """Get generation statistics."""
        return self._stats.copy()

    def _print_statistics(self, cpg: CodePropertyGraph):
        """Print generation statistics."""
        cpg_stats = cpg.get_statistics()

        print("\n" + "=" * 70)
        print("CPG GENERATION STATISTICS")
        print("=" * 70)

        print(f"\nFiles:")
        print(f"  Scanned:  {self._stats['files_scanned']}")
        print(f"  Parsed:   {self._stats['files_parsed']}")
        print(f"  Failed:   {self._stats['files_failed']}")
        print(f"  Total Lines: {self._stats['total_lines']:,}")

        print(f"\nGraph:")
        print(f"  Nodes:    {cpg_stats['total_nodes']:,}")
        print(f"  Edges:    {cpg_stats['total_edges']:,}")
        print(f"  Functions: {cpg_stats['functions']}")

        print(f"\nPerformance:")
        print(f"  Parse Time:    {self._stats['parse_time']:.2f}s")
        print(f"  Analysis Time: {self._stats['analysis_time']:.2f}s")
        print(f"  Total Time:    {self._stats['total_time']:.2f}s")

        if self._stats['total_lines'] > 0:
            loc_per_sec = self._stats['total_lines'] / self._stats['total_time']
            print(f"  Throughput:    {loc_per_sec:,.0f} LOC/sec")
