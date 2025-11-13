"""
Python Client SDK for CPG Platform API.

Provides a simple interface for interacting with the GraphRAG API.
"""

import requests
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, asdict
import json


@dataclass
class CodeContext:
    """Code context from GraphRAG."""
    file_path: str
    function_name: str
    code_snippet: str
    line_start: int
    line_end: int
    relevance_score: float


class CPGClient:
    """
    Client for CPG Platform API.

    Example:
        client = CPGClient(
            base_url="https://api.cpg-platform.io",
            api_key="your_api_key"
        )

        # Get code context for AI assistant
        context = client.get_context(
            "How do I refactor the authentication module?"
        )

        for code in context.relevant_code:
            print(f"{code.file_path}: {code.function_name}")
            print(code.code_snippet)
    """

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        api_key: Optional[str] = None,
        timeout: int = 30,
    ):
        """
        Initialize CPG client.

        Args:
            base_url: API base URL
            api_key: API key for authentication
            timeout: Request timeout in seconds
        """
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.session = requests.Session()

        if api_key:
            self.session.headers.update({"X-API-Key": api_key})

    def query(
        self,
        query: str,
        parameters: Optional[Dict[str, Any]] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        """
        Execute a graph query.

        Args:
            query: Query string
            parameters: Query parameters
            limit: Maximum results to return

        Returns:
            Query results
        """
        response = self.session.post(
            f"{self.base_url}/api/v1/query",
            json={
                "query": query,
                "parameters": parameters or {},
                "limit": limit,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def semantic_search(
        self,
        query: str,
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Semantic code search.

        Args:
            query: Natural language query
            limit: Maximum results
            filters: Additional filters

        Returns:
            Search results
        """
        response = self.session.post(
            f"{self.base_url}/api/v1/semantic-search",
            json={
                "query": query,
                "limit": limit,
                "filters": filters or {},
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def get_context(
        self,
        query: str,
        max_tokens: int = 4000,
        include_callers: bool = True,
        include_callees: bool = True,
        expansion_depth: int = 2,
    ) -> Dict[str, Any]:
        """
        Get code context for AI assistant (GraphRAG endpoint).

        This is the primary endpoint used by GitHub Copilot, Cursor, etc.

        Args:
            query: Natural language query
            max_tokens: Maximum tokens for context
            include_callers: Include caller functions
            include_callees: Include callee functions
            expansion_depth: Graph expansion depth

        Returns:
            GraphRAG response with code context
        """
        response = self.session.post(
            f"{self.base_url}/api/v1/context",
            json={
                "query": query,
                "max_tokens": max_tokens,
                "include_callers": include_callers,
                "include_callees": include_callees,
                "expansion_depth": expansion_depth,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def get_stats(self) -> Dict[str, Any]:
        """
        Get graph statistics.

        Returns:
            Graph statistics
        """
        response = self.session.get(
            f"{self.base_url}/api/v1/graph/stats",
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def health_check(self) -> Dict[str, Any]:
        """
        Check API health.

        Returns:
            Health status
        """
        response = self.session.get(
            f"{self.base_url}/api/v1/health",
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.session.close()


# Convenience functions

def get_context_for_query(
    query: str,
    api_key: Optional[str] = None,
    base_url: str = "http://localhost:8000",
    **kwargs
) -> Dict[str, Any]:
    """
    Quick helper to get context for a query.

    Example:
        context = get_context_for_query(
            "How do I add authentication?",
            api_key="your_key"
        )
    """
    with CPGClient(base_url=base_url, api_key=api_key) as client:
        return client.get_context(query, **kwargs)
