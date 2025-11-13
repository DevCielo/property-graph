"""
Main query engine for Code Property Graphs.

Provides both structural queries (pattern matching) and semantic search.
"""

import time
from typing import Any, Dict, List, Optional

from property_graph_engine.query.query_executor import QueryExecutor
from property_graph_engine.query.query_parser import QueryParser
from property_graph_engine.storage.graph_db import GraphDB


class QueryEngine:
    """
    Query engine for Code Property Graphs.

    Supports:
    - Structural queries with pattern matching
    - Path finding
    - Semantic code search (optional)
    """

    def __init__(self, db: GraphDB, enable_semantic_search: bool = False):
        """
        Initialize query engine.

        Args:
            db: GraphDB instance
            enable_semantic_search: Enable semantic search with embeddings
        """
        self.db = db
        self.parser = QueryParser()
        self.executor = QueryExecutor(db)

        # Semantic search components (lazy loaded)
        self._semantic_search_enabled = enable_semantic_search
        self._embeddings = None
        self._index = None
        self._node_ids = None

        if enable_semantic_search:
            self._init_semantic_search()

    def execute(self, query: str) -> Dict[str, Any]:
        """
        Execute a query and return results.

        Args:
            query: Query string in DSL format

        Returns:
            Dictionary with results and metadata

        Examples:
            >>> results = engine.execute('MATCH (f:Function WHERE name = "main")')
            >>> results = engine.execute('FIND PATH FROM (a:Function name="login") TO (b:Function name="query")')
        """
        start_time = time.time()

        try:
            # Parse query
            parsed_query = self.parser.parse(query)

            # Execute query based on type
            if hasattr(parsed_query, "from_pattern"):  # PathQuery
                results = self.executor.execute_path_query(parsed_query)
                result_type = "paths"
            else:  # MatchQuery
                results = self.executor.execute_match_query(parsed_query)
                result_type = "matches"

            elapsed = time.time() - start_time

            return {
                "success": True,
                "type": result_type,
                "results": results,
                "count": len(results),
                "query_time": elapsed,
                "query": query,
            }

        except Exception as e:
            elapsed = time.time() - start_time
            return {
                "success": False,
                "error": str(e),
                "query_time": elapsed,
                "query": query,
            }

    def semantic_search(
        self, query_text: str, top_k: int = 10, node_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Perform semantic search for similar code.

        Args:
            query_text: Natural language or code snippet to search for
            top_k: Number of results to return
            node_type: Optional node type filter (e.g., "function")

        Returns:
            Dictionary with results and similarity scores

        Examples:
            >>> results = engine.semantic_search("function that validates user input")
            >>> results = engine.semantic_search("def calculate_total(items):", node_type="function")
        """
        if not self._semantic_search_enabled:
            return {
                "success": False,
                "error": "Semantic search not enabled. Initialize with enable_semantic_search=True",
            }

        start_time = time.time()

        try:
            # Get embedding for query
            query_embedding = self._embed_text(query_text)

            # Search index
            if self._index is None or len(self._node_ids) == 0:
                return {
                    "success": True,
                    "results": [],
                    "count": 0,
                    "query_time": time.time() - start_time,
                }

            # Perform similarity search
            import numpy as np

            distances, indices = self._index.search(
                np.array([query_embedding], dtype=np.float32), min(top_k, len(self._node_ids))
            )

            # Get nodes and compute similarity scores
            results = []
            for idx, distance in zip(indices[0], distances[0]):
                if idx < len(self._node_ids):
                    node_id = self._node_ids[idx]
                    node = self.db.get_node(node_id)

                    if node:
                        # Filter by node type if specified
                        if node_type and node.get("type") != node_type.lower():
                            continue

                        # Convert distance to similarity score (cosine similarity)
                        similarity = 1 - (distance / 2)  # Normalize to 0-1

                        results.append({"node": node, "score": float(similarity)})

            # Limit to top_k after filtering
            results = results[:top_k]

            elapsed = time.time() - start_time

            return {
                "success": True,
                "results": results,
                "count": len(results),
                "query_time": elapsed,
                "query": query_text,
            }

        except Exception as e:
            elapsed = time.time() - start_time
            return {
                "success": False,
                "error": str(e),
                "query_time": elapsed,
                "query": query_text,
            }

    def hybrid_search(
        self,
        structural_query: str,
        semantic_query: str,
        top_k: int = 10,
        structural_weight: float = 0.5,
    ) -> Dict[str, Any]:
        """
        Combine structural and semantic search.

        Args:
            structural_query: DSL query string
            semantic_query: Natural language or code snippet
            top_k: Number of results to return
            structural_weight: Weight for structural results (0.0 to 1.0)

        Returns:
            Dictionary with combined results
        """
        # Execute both searches
        structural_results = self.execute(structural_query)
        semantic_results = self.semantic_search(semantic_query, top_k=top_k * 2)

        if not structural_results["success"] or not semantic_results["success"]:
            return {
                "success": False,
                "error": "One or both queries failed",
            }

        # Combine and rank results
        # This is a simple implementation - could be more sophisticated
        combined_scores = {}

        # Add structural results
        for result in structural_results.get("results", []):
            if isinstance(result, dict):
                for node in result.values():
                    if isinstance(node, dict) and "id" in node:
                        node_id = node["id"]
                        combined_scores[node_id] = {
                            "node": node,
                            "score": structural_weight,
                        }

        # Add semantic results
        semantic_weight = 1.0 - structural_weight
        for result in semantic_results.get("results", []):
            node = result["node"]
            node_id = node["id"]
            score = result["score"] * semantic_weight

            if node_id in combined_scores:
                combined_scores[node_id]["score"] += score
            else:
                combined_scores[node_id] = {"node": node, "score": score}

        # Sort by score and return top k
        ranked_results = sorted(
            combined_scores.values(), key=lambda x: x["score"], reverse=True
        )[:top_k]

        return {
            "success": True,
            "results": ranked_results,
            "count": len(ranked_results),
        }

    def _init_semantic_search(self):
        """Initialize semantic search components."""
        try:
            from sentence_transformers import SentenceTransformer
            import faiss
            import numpy as np

            # Load pre-trained model
            # Using a smaller, faster model suitable for code
            self._model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

            # Build index for existing nodes
            self._build_semantic_index()

        except ImportError:
            print(
                "Warning: sentence-transformers or faiss not installed. "
                "Semantic search disabled."
            )
            print("Install with: pip install sentence-transformers faiss-cpu")
            self._semantic_search_enabled = False

    def _build_semantic_index(self):
        """Build FAISS index for semantic search."""
        try:
            import faiss
            import numpy as np

            # Get all function nodes
            functions = self.db.query_nodes(node_type="function")

            if not functions:
                self._index = None
                self._node_ids = []
                return

            # Generate embeddings for all functions
            embeddings = []
            node_ids = []

            for func in functions:
                # Create text representation of function
                text = self._node_to_text(func)
                embedding = self._embed_text(text)

                embeddings.append(embedding)
                node_ids.append(func["id"])

            # Build FAISS index
            embeddings_array = np.array(embeddings, dtype=np.float32)

            # Use L2 distance (can be changed to inner product)
            dimension = embeddings_array.shape[1]
            index = faiss.IndexFlatL2(dimension)
            index.add(embeddings_array)

            self._index = index
            self._node_ids = node_ids

        except Exception as e:
            print(f"Warning: Failed to build semantic index: {e}")
            self._index = None
            self._node_ids = []

    def _embed_text(self, text: str):
        """Generate embedding for text."""
        if not hasattr(self, "_model"):
            raise RuntimeError("Semantic search not initialized")

        embedding = self._model.encode(text)
        return embedding

    def _node_to_text(self, node: Dict[str, Any]) -> str:
        """Convert a node to text for embedding."""
        parts = []

        if node.get("name"):
            parts.append(f"name: {node['name']}")

        if node.get("type"):
            parts.append(f"type: {node['type']}")

        if node.get("docstring"):
            parts.append(f"doc: {node['docstring']}")

        if node.get("parameters"):
            params = node["parameters"]
            if isinstance(params, list):
                parts.append(f"parameters: {', '.join(params)}")

        return " ".join(parts)

    def get_statistics(self) -> Dict[str, Any]:
        """Get query engine statistics."""
        db_stats = self.db.get_statistics()

        stats = {
            "database": db_stats,
            "semantic_search_enabled": self._semantic_search_enabled,
        }

        if self._semantic_search_enabled and self._index:
            stats["indexed_nodes"] = len(self._node_ids) if self._node_ids else 0

        return stats

    def __repr__(self):
        return (
            f"QueryEngine(db={self.db}, "
            f"semantic_search={self._semantic_search_enabled})"
        )
