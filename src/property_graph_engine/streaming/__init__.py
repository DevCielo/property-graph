"""
Kafka Event Streaming Module

Production-grade event streaming pipeline for CPG updates using Kafka.
Replaces polling-based architecture with event-driven processing.
"""

from property_graph_engine.streaming.events import (
    CommitEvent,
    AnalysisTask,
    GraphUpdateEvent,
)
from property_graph_engine.streaming.producer import CommitProducer
from property_graph_engine.streaming.processor import ChangeDetectionProcessor
from property_graph_engine.streaming.consumer import GraphUpdateConsumer

__all__ = [
    "CommitEvent",
    "AnalysisTask",
    "GraphUpdateEvent",
    "CommitProducer",
    "ChangeDetectionProcessor",
    "GraphUpdateConsumer",
]
