"""
Query parser for CPG query DSL.

Supports a Cypher-like query language:
- MATCH (n:NodeType WHERE property = value)
- MATCH (a)-[:EdgeType]->(b)
- FIND PATH FROM (a) TO (b)
"""

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class NodePattern:
    """Represents a node pattern in a query."""

    variable: str  # Variable name (e.g., 'f', 'a', 'b')
    node_type: Optional[str] = None  # Node type (e.g., 'Function', 'Class')
    properties: Dict[str, Any] = None  # Property constraints

    def __post_init__(self):
        if self.properties is None:
            self.properties = {}


@dataclass
class EdgePattern:
    """Represents an edge pattern in a query."""

    edge_type: Optional[str] = None  # Edge type (e.g., 'calls', 'contains')
    direction: str = "out"  # 'out', 'in', or 'both'


@dataclass
class PathQuery:
    """Represents a path-finding query."""

    from_pattern: NodePattern
    to_pattern: NodePattern
    max_hops: Optional[int] = None
    edge_types: Optional[List[str]] = None


@dataclass
class MatchQuery:
    """Represents a pattern matching query."""

    patterns: List[Tuple[NodePattern, Optional[EdgePattern], Optional[NodePattern]]]
    return_vars: List[str]


class QueryParser:
    """
    Parser for CPG query DSL.

    Supported syntax:
    - MATCH (f:Function WHERE name = "main")
    - MATCH (f:Function WHERE name CONTAINS "test")
    - MATCH (a:Function)-[:calls]->(b:Function WHERE name = "helper")
    - FIND PATH FROM (a:Function name="main") TO (b:Function name="query_db")
    - FIND PATH FROM (a) TO (b) MAX HOPS 5
    """

    # Regex patterns for parsing
    NODE_PATTERN = r'\((\w+)(?::(\w+))?\s*(?:(?:WHERE\s+)?([^)]+))?\)'
    EDGE_PATTERN = r'-\[:(\w+)\]->'
    UNDIRECTED_EDGE = r'-\[:(\w+)\]-'
    INCOMING_EDGE = r'<-\[:(\w+)\]-'

    def parse(self, query: str) -> Any:
        """
        Parse a query string into a query object.

        Args:
            query: Query string in DSL format

        Returns:
            PathQuery or MatchQuery object

        Raises:
            ValueError: If query syntax is invalid
        """
        query = query.strip()

        if query.startswith("FIND PATH"):
            return self._parse_path_query(query)
        elif query.startswith("MATCH"):
            return self._parse_match_query(query)
        else:
            raise ValueError(f"Unknown query type: {query[:20]}...")

    def _parse_path_query(self, query: str) -> PathQuery:
        """Parse a FIND PATH query."""
        # Extract FROM and TO patterns
        from_match = re.search(r'FROM\s+' + self.NODE_PATTERN, query)
        to_match = re.search(r'TO\s+' + self.NODE_PATTERN, query)

        if not from_match or not to_match:
            raise ValueError("FIND PATH requires FROM and TO clauses")

        from_pattern = self._parse_node_pattern(from_match.groups())
        to_pattern = self._parse_node_pattern(to_match.groups())

        # Extract MAX HOPS if present
        max_hops = None
        hops_match = re.search(r'MAX HOPS\s+(\d+)', query)
        if hops_match:
            max_hops = int(hops_match.group(1))

        # Extract edge types if present
        edge_types = None
        edge_match = re.search(r'VIA\s+\[:(\w+(?:,\s*\w+)*)\]', query)
        if edge_match:
            edge_types = [e.strip() for e in edge_match.group(1).split(',')]

        return PathQuery(
            from_pattern=from_pattern,
            to_pattern=to_pattern,
            max_hops=max_hops,
            edge_types=edge_types,
        )

    def _parse_match_query(self, query: str) -> MatchQuery:
        """Parse a MATCH query."""
        # Remove MATCH keyword
        pattern_str = query[5:].strip()

        # Extract RETURN clause if present
        return_vars = []
        if " RETURN " in pattern_str:
            pattern_str, return_clause = pattern_str.split(" RETURN ", 1)
            return_vars = [v.strip() for v in return_clause.split(',')]

        # Parse pattern
        patterns = self._parse_pattern(pattern_str)

        # If no RETURN clause, return all variables
        if not return_vars:
            for node_a, edge, node_b in patterns:
                if node_a.variable:
                    return_vars.append(node_a.variable)
                if node_b and node_b.variable:
                    return_vars.append(node_b.variable)
            return_vars = list(dict.fromkeys(return_vars))  # Remove duplicates

        return MatchQuery(patterns=patterns, return_vars=return_vars)

    def _parse_pattern(
        self, pattern_str: str
    ) -> List[Tuple[NodePattern, Optional[EdgePattern], Optional[NodePattern]]]:
        """Parse a pattern string into node and edge patterns."""
        patterns = []

        # Find all node patterns
        nodes = list(re.finditer(self.NODE_PATTERN, pattern_str))

        if len(nodes) == 1:
            # Single node pattern
            node_pattern = self._parse_node_pattern(nodes[0].groups())
            patterns.append((node_pattern, None, None))
        else:
            # Multiple nodes with edges
            for i in range(len(nodes) - 1):
                node_a = self._parse_node_pattern(nodes[i].groups())

                # Find edge between this node and next
                start_pos = nodes[i].end()
                end_pos = nodes[i + 1].start()
                edge_str = pattern_str[start_pos:end_pos]

                edge_pattern = self._parse_edge_pattern(edge_str)
                node_b = self._parse_node_pattern(nodes[i + 1].groups())

                patterns.append((node_a, edge_pattern, node_b))

        return patterns

    def _parse_node_pattern(self, groups: Tuple) -> NodePattern:
        """Parse a node pattern from regex groups."""
        variable, node_type, where_clause = groups

        properties = {}
        if where_clause:
            properties = self._parse_where_clause(where_clause)

        return NodePattern(
            variable=variable, node_type=node_type, properties=properties
        )

    def _parse_edge_pattern(self, edge_str: str) -> EdgePattern:
        """Parse an edge pattern from string."""
        # Check for incoming edge
        if match := re.search(self.INCOMING_EDGE, edge_str):
            return EdgePattern(edge_type=match.group(1), direction="in")

        # Check for outgoing edge
        if match := re.search(self.EDGE_PATTERN, edge_str):
            return EdgePattern(edge_type=match.group(1), direction="out")

        # Check for undirected edge
        if match := re.search(self.UNDIRECTED_EDGE, edge_str):
            return EdgePattern(edge_type=match.group(1), direction="both")

        # No edge type specified
        return EdgePattern(direction="out")

    def _parse_where_clause(self, where_clause: str) -> Dict[str, Any]:
        """Parse WHERE clause into property constraints."""
        if not where_clause:
            return {}

        properties = {}

        # Remove WHERE keyword if present
        where_clause = re.sub(r'^\s*WHERE\s+', '', where_clause, flags=re.IGNORECASE).strip()

        # Split by AND
        conditions = re.split(r'\s+AND\s+', where_clause, flags=re.IGNORECASE)

        for condition in conditions:
            condition = condition.strip()

            # Handle CONTAINS operator
            if match := re.match(r'(\w+)\s+CONTAINS\s+"(.+?)"', condition, re.IGNORECASE):
                prop_name, value = match.groups()
                properties[prop_name] = {"operator": "contains", "value": value}

            # Handle = operator with quotes
            elif match := re.match(r'(\w+)\s*=\s*"(.+?)"', condition):
                prop_name, value = match.groups()
                properties[prop_name] = {"operator": "equals", "value": value}

            # Handle numeric comparison
            elif match := re.match(r'(\w+)\s*([><=]+)\s*(\d+)', condition):
                prop_name, operator, value = match.groups()
                properties[prop_name] = {
                    "operator": operator,
                    "value": int(value) if value.isdigit() else float(value),
                }

        return properties

    def __repr__(self):
        return "QueryParser()"
