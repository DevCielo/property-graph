"""
Graph Update Module

This module provides efficient in-place updates to Code Property Graphs (CPGs)
without requiring full rebuilds. It computes minimal diffs and applies atomic
updates while maintaining consistency and referential integrity.
"""

from property_graph_engine.updates.graph_differ import GraphDiffer
from property_graph_engine.updates.graph_updater import GraphUpdater

__all__ = ["GraphDiffer", "GraphUpdater"]
