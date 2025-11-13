"""
Incremental Update Service

Real-time CPG update pipeline that monitors Git repositories and applies
incremental updates on every commit.
"""

from property_graph_engine.service.orchestrator import CPGOrchestrator
from property_graph_engine.service.watcher import CommitWatcher
from property_graph_engine.service.state_manager import StateManager

__all__ = ["CPGOrchestrator", "CommitWatcher", "StateManager"]
