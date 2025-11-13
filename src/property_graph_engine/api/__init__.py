"""
REST API for CPG System.

This module provides a FastAPI-based REST API for querying
and searching Code Property Graphs.
"""

from property_graph_engine.api.server import create_app

__all__ = ["create_app"]
