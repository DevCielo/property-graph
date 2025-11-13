"""
Graph Database Storage Layer using SQLite.

Provides efficient storage and querying of Code Property Graphs with:
- Fast single-node lookups (<10ms)
- Efficient neighborhood queries (<100ms for 2-hop)
- Pattern matching
- Caching for hot paths
"""

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from property_graph_engine.cpg.code_property_graph import CodePropertyGraph


class GraphDB:
    """
    Graph database for storing and querying Code Property Graphs.

    Uses SQLite as the backend with custom optimizations for graph queries:
    - Indexed node lookups by id, name, type, file_path
    - Adjacency list caching for frequently accessed paths
    - Efficient neighbor traversal with edge type filtering
    - Pattern matching for subgraph queries
    """

    def __init__(self, db_path: str, cache_size: int = 1000):
        """
        Initialize the graph database.

        Args:
            db_path: Path to the SQLite database file
            cache_size: Maximum number of adjacency lists to cache
        """
        self.db_path = db_path
        self.cache_size = cache_size
        self._adjacency_cache: Dict[str, List[Tuple[str, str]]] = {}
        self._cache_hits = 0
        self._cache_misses = 0

        # Create database and schema
        self._init_db()

    def _init_db(self):
        """Initialize database schema with tables and indexes."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Nodes table - stores all graph nodes
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS nodes (
                id TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                name TEXT,
                file_path TEXT,
                line_number INTEGER,
                column_number INTEGER,
                code_snippet TEXT,
                properties TEXT
            )
        """)

        # Edges table - stores all graph edges
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                edge_type TEXT NOT NULL,
                properties TEXT,
                FOREIGN KEY (source_id) REFERENCES nodes(id),
                FOREIGN KEY (target_id) REFERENCES nodes(id)
            )
        """)

        # Create indexes for fast lookups
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_nodes_type ON nodes(type)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_nodes_name ON nodes(name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_nodes_file_path ON nodes(file_path)")
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_nodes_name_type ON nodes(name, type)"
        )

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target_id)")
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_edges_type ON edges(edge_type)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_edges_source_type ON edges(source_id, edge_type)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_edges_target_type ON edges(target_id, edge_type)"
        )

        # Metadata table for database info
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)

        conn.commit()
        conn.close()

    def insert_graph(self, cpg: CodePropertyGraph, clear_existing: bool = True):
        """
        Insert an entire Code Property Graph into the database.

        Args:
            cpg: The CodePropertyGraph to insert
            clear_existing: If True, clear existing data before inserting

        Returns:
            Statistics about the insertion
        """
        start_time = time.time()

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # Clear existing data if requested
            if clear_existing:
                cursor.execute("DELETE FROM edges")
                cursor.execute("DELETE FROM nodes")
                self._adjacency_cache.clear()

            # Insert nodes
            nodes_inserted = 0
            for node_id, node_data in cpg.graph.nodes(data=True):
                properties = {k: v for k, v in node_data.items()}

                # Extract common fields
                node_type = properties.pop("type", "unknown")
                name = properties.pop("name", None)
                file_path = properties.pop("file_path", None)
                line_number = properties.pop("line_number", None)
                column_number = properties.pop("column_number", None)

                # Store remaining properties as JSON
                properties_json = json.dumps(properties) if properties else None

                cursor.execute(
                    """
                    INSERT INTO nodes (id, type, name, file_path, line_number,
                                     column_number, properties)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        node_id,
                        node_type,
                        name,
                        file_path,
                        line_number,
                        column_number,
                        properties_json,
                    ),
                )
                nodes_inserted += 1

            # Insert edges
            edges_inserted = 0
            for source, target, edge_data in cpg.graph.edges(data=True):
                properties = {k: v for k, v in edge_data.items()}

                # Extract edge type
                edge_type = properties.pop("type", "unknown")

                # Store remaining properties as JSON
                properties_json = json.dumps(properties) if properties else None

                cursor.execute(
                    """
                    INSERT INTO edges (source_id, target_id, edge_type, properties)
                    VALUES (?, ?, ?, ?)
                    """,
                    (source, target, edge_type, properties_json),
                )
                edges_inserted += 1

            # Store metadata
            cursor.execute(
                "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
                ("cpg_name", cpg.name),
            )
            cursor.execute(
                "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
                ("node_count", str(nodes_inserted)),
            )
            cursor.execute(
                "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
                ("edge_count", str(edges_inserted)),
            )

            conn.commit()

            elapsed = time.time() - start_time

            return {
                "nodes_inserted": nodes_inserted,
                "edges_inserted": edges_inserted,
                "time_seconds": elapsed,
                "nodes_per_second": nodes_inserted / elapsed if elapsed > 0 else 0,
            }

        finally:
            conn.close()

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a single node by ID.

        Args:
            node_id: The node ID to fetch

        Returns:
            Node data as a dictionary, or None if not found
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            cursor.execute(
                """
                SELECT id, type, name, file_path, line_number, column_number,
                       code_snippet, properties
                FROM nodes
                WHERE id = ?
                """,
                (node_id,),
            )

            row = cursor.fetchone()
            if not row:
                return None

            # Convert row to dictionary
            node = dict(row)

            # Parse JSON properties
            if node["properties"]:
                extra_props = json.loads(node["properties"])
                node.update(extra_props)

            del node["properties"]

            return node

        finally:
            conn.close()

    def get_node_by_name(
        self, name: str, node_type: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Get a node by name and optionally type.

        Args:
            name: The node name to search for
            node_type: Optional node type to filter by

        Returns:
            First matching node, or None if not found
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            if node_type:
                cursor.execute(
                    """
                    SELECT id, type, name, file_path, line_number, column_number,
                           code_snippet, properties
                    FROM nodes
                    WHERE name = ? AND type = ?
                    LIMIT 1
                    """,
                    (name, node_type),
                )
            else:
                cursor.execute(
                    """
                    SELECT id, type, name, file_path, line_number, column_number,
                           code_snippet, properties
                    FROM nodes
                    WHERE name = ?
                    LIMIT 1
                    """,
                    (name,),
                )

            row = cursor.fetchone()
            if not row:
                return None

            node = dict(row)
            if node["properties"]:
                extra_props = json.loads(node["properties"])
                node.update(extra_props)
            del node["properties"]

            return node

        finally:
            conn.close()

    def get_neighbors(
        self,
        node_id: str,
        edge_type: Optional[str] = None,
        direction: str = "outgoing",
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get all neighbors of a node.

        Args:
            node_id: The node ID to get neighbors for
            edge_type: Optional edge type to filter by
            direction: "outgoing", "incoming", or "both"
            limit: Maximum number of neighbors to return

        Returns:
            List of neighbor nodes
        """
        # Check cache first
        cache_key = f"{node_id}:{edge_type}:{direction}"
        if cache_key in self._adjacency_cache:
            self._cache_hits += 1
            neighbor_ids = self._adjacency_cache[cache_key]
        else:
            self._cache_misses += 1
            neighbor_ids = self._fetch_neighbor_ids(node_id, edge_type, direction)

            # Update cache (with LRU eviction)
            if len(self._adjacency_cache) >= self.cache_size:
                # Simple FIFO eviction (could be improved to LRU)
                self._adjacency_cache.pop(next(iter(self._adjacency_cache)))
            self._adjacency_cache[cache_key] = neighbor_ids

        # Fetch full node data for neighbors
        if limit:
            neighbor_ids = neighbor_ids[:limit]

        return [self.get_node(nid) for nid in neighbor_ids if self.get_node(nid)]

    def _fetch_neighbor_ids(
        self, node_id: str, edge_type: Optional[str], direction: str
    ) -> List[str]:
        """Fetch neighbor IDs from database."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            neighbor_ids = []

            if direction in ("outgoing", "both"):
                if edge_type:
                    cursor.execute(
                        "SELECT target_id FROM edges WHERE source_id = ? AND edge_type = ?",
                        (node_id, edge_type),
                    )
                else:
                    cursor.execute(
                        "SELECT target_id FROM edges WHERE source_id = ?", (node_id,)
                    )
                neighbor_ids.extend([row[0] for row in cursor.fetchall()])

            if direction in ("incoming", "both"):
                if edge_type:
                    cursor.execute(
                        "SELECT source_id FROM edges WHERE target_id = ? AND edge_type = ?",
                        (node_id, edge_type),
                    )
                else:
                    cursor.execute(
                        "SELECT source_id FROM edges WHERE target_id = ?", (node_id,)
                    )
                neighbor_ids.extend([row[0] for row in cursor.fetchall()])

            return neighbor_ids

        finally:
            conn.close()

    def query_nodes(
        self,
        node_type: Optional[str] = None,
        name_pattern: Optional[str] = None,
        file_path: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Query nodes by various criteria.

        Args:
            node_type: Filter by node type
            name_pattern: Filter by name (supports SQL LIKE patterns)
            file_path: Filter by file path (supports SQL LIKE patterns)
            limit: Maximum number of results

        Returns:
            List of matching nodes
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            query = "SELECT * FROM nodes WHERE 1=1"
            params = []

            if node_type:
                query += " AND type = ?"
                params.append(node_type)

            if name_pattern:
                query += " AND name LIKE ?"
                params.append(name_pattern)

            if file_path:
                query += " AND file_path LIKE ?"
                params.append(file_path)

            if limit:
                query += f" LIMIT {limit}"

            cursor.execute(query, params)

            nodes = []
            for row in cursor.fetchall():
                node = dict(row)
                if node["properties"]:
                    extra_props = json.loads(node["properties"])
                    node.update(extra_props)
                del node["properties"]
                nodes.append(node)

            return nodes

        finally:
            conn.close()

    def query_pattern(
        self, start_node_id: str, pattern: List[Tuple[str, str]]
    ) -> List[List[str]]:
        """
        Find paths matching a pattern from a start node.

        Args:
            start_node_id: ID of the starting node
            pattern: List of (direction, edge_type) tuples
                    direction: "out" or "in"
                    edge_type: type of edge to traverse

        Returns:
            List of paths, where each path is a list of node IDs

        Example:
            # Find: start_node --calls--> X --calls--> Y
            pattern = [("out", "calls"), ("out", "calls")]
            paths = db.query_pattern(start_node_id, pattern)
        """
        paths = [[start_node_id]]

        for direction, edge_type in pattern:
            new_paths = []

            for path in paths:
                last_node = path[-1]

                # Get neighbors based on pattern
                dir_param = "outgoing" if direction == "out" else "incoming"
                neighbors = self.get_neighbors(last_node, edge_type, dir_param)

                # Extend path with each neighbor
                for neighbor in neighbors:
                    new_path = path + [neighbor["id"]]
                    new_paths.append(new_path)

            paths = new_paths

            # Stop if no paths found
            if not paths:
                break

        return paths

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get database statistics.

        Returns:
            Dictionary with database statistics
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # Get node count
            cursor.execute("SELECT COUNT(*) FROM nodes")
            node_count = cursor.fetchone()[0]

            # Get edge count
            cursor.execute("SELECT COUNT(*) FROM edges")
            edge_count = cursor.fetchone()[0]

            # Get node type distribution
            cursor.execute("SELECT type, COUNT(*) FROM nodes GROUP BY type")
            node_types = {row[0]: row[1] for row in cursor.fetchall()}

            # Get edge type distribution
            cursor.execute("SELECT edge_type, COUNT(*) FROM edges GROUP BY edge_type")
            edge_types = {row[0]: row[1] for row in cursor.fetchall()}

            # Get cache statistics
            total_cache_requests = self._cache_hits + self._cache_misses
            cache_hit_rate = (
                self._cache_hits / total_cache_requests if total_cache_requests > 0 else 0
            )

            return {
                "node_count": node_count,
                "edge_count": edge_count,
                "node_types": node_types,
                "edge_types": edge_types,
                "cache_size": len(self._adjacency_cache),
                "cache_hits": self._cache_hits,
                "cache_misses": self._cache_misses,
                "cache_hit_rate": cache_hit_rate,
            }

        finally:
            conn.close()

    def clear_cache(self):
        """Clear the adjacency list cache."""
        self._adjacency_cache.clear()
        self._cache_hits = 0
        self._cache_misses = 0

    def close(self):
        """Close the database connection and clear cache."""
        self.clear_cache()

    def __repr__(self) -> str:
        """String representation."""
        stats = self.get_statistics()
        return (
            f"GraphDB('{self.db_path}', nodes={stats['node_count']}, "
            f"edges={stats['edge_count']})"
        )
