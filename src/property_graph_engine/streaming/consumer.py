"""
Graph Update Consumer

Consumes analysis tasks, re-analyzes functions, and applies graph updates (Mini-Project 3B).
Emits update events after successful application.
"""

import logging
import time
import uuid
from typing import Dict, Optional

from property_graph_engine.cpg.cpg_generator import CPGGenerator
from property_graph_engine.storage.graph_db import GraphDB
from property_graph_engine.streaming.events import AnalysisTask, GraphUpdateEvent
from property_graph_engine.updates import GraphUpdater

# Try to import confluent_kafka
try:
    from confluent_kafka import Consumer as KafkaConsumer
    from confluent_kafka import Producer as KafkaProducer

    KAFKA_AVAILABLE = True
except ImportError:
    KAFKA_AVAILABLE = False
    KafkaConsumer = None
    KafkaProducer = None

logger = logging.getLogger(__name__)


class GraphUpdateConsumer:
    """
    Consumer that:
    1. Consumes analysis tasks from 'analysis-tasks' topic
    2. Re-analyzes affected functions
    3. Applies graph updates (Mini-Project 3B)
    4. Emits update events to 'graph-updates' topic
    """

    def __init__(
        self,
        db_path: str,
        bootstrap_servers: str = "localhost:9092",
        input_topic: str = "analysis-tasks",
        output_topic: str = "graph-updates",
        dead_letter_topic: str = "failed-tasks",
        consumer_group: str = "graph-update-consumer",
        enable_transactions: bool = True,
    ):
        """
        Initialize graph update consumer.

        Args:
            db_path: Path to graph database
            bootstrap_servers: Kafka bootstrap servers
            input_topic: Topic to consume analysis tasks from
            output_topic: Topic to produce update events to
            dead_letter_topic: Topic for failed tasks
            consumer_group: Kafka consumer group ID
            enable_transactions: Enable exactly-once semantics
        """
        self.db_path = db_path
        self.input_topic = input_topic
        self.output_topic = output_topic
        self.dead_letter_topic = dead_letter_topic
        self._running = False

        # Initialize components
        self.db = GraphDB(db_path)
        self.cpg_generator = CPGGenerator()
        self.updater = GraphUpdater(self.db, self.cpg_generator)

        # Consumer configuration
        consumer_config = {
            "bootstrap.servers": bootstrap_servers,
            "group.id": consumer_group,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
            "max.poll.interval.ms": 600000,  # 10 minutes for complex updates
            "session.timeout.ms": 45000,
        }

        # Producer configuration
        producer_config = {
            "bootstrap.servers": bootstrap_servers,
            "client.id": f"graph-updater-{consumer_group}",
            "acks": "all",
            "enable.idempotence": True,
            "retries": 10,
        }

        if enable_transactions:
            producer_config["transactional.id"] = f"graph-updater-{int(time.time())}"

        if KAFKA_AVAILABLE:
            self.consumer = KafkaConsumer(consumer_config)
            self.producer = KafkaProducer(producer_config)
            if enable_transactions:
                self.producer.init_transactions()
            self.consumer.subscribe([input_topic])
        else:
            self.consumer = None
            self.producer = None
            logger.warning("Kafka not available, running in mock mode")

    def process_analysis_task(self, task: AnalysisTask) -> GraphUpdateEvent:
        """
        Process an analysis task and apply graph updates.

        Args:
            task: AnalysisTask to process

        Returns:
            GraphUpdateEvent with results
        """
        start_time = time.time()
        logger.info(f"Processing task: {task.function_name} ({task.change_type})")

        try:
            # For now, simplified implementation
            # In production, would re-parse the function and generate CPG

            # Placeholder: create empty changeset for now
            from property_graph_engine.changes.changeset import ChangeSet, FunctionChange, ChangeType

            changeset = ChangeSet(commit_sha=task.commit_sha)
            changeset.affected_functions.append(
                FunctionChange(
                    function_id=task.function_id,
                    name=task.function_name,
                    file_path=task.file_path,
                    change_type=ChangeType(task.change_type),
                    old_signature=task.old_signature,
                    new_signature=task.new_signature,
                    signature_changed=task.signature_changed,
                )
            )

            # Apply graph updates (simplified)
            result = self.updater.apply_incremental_update(changeset, {})

            # Create update event
            event = GraphUpdateEvent(
                update_id=str(uuid.uuid4()),
                commit_sha=task.commit_sha,
                repository_path=task.repository_path,
                nodes_added=0,
                nodes_deleted=0,
                nodes_updated=result.nodes_affected if result.success else 0,
                edges_added=0,
                edges_deleted=0,
                edges_updated=result.edges_affected if result.success else 0,
                functions_affected=1,
                processing_time=time.time() - start_time,
                success=result.success,
                error_message=result.error_message if not result.success else None,
                timestamp=time.time(),
            )

            logger.info(f"Completed task: {task.function_name} in {event.processing_time:.3f}s")
            return event

        except Exception as e:
            logger.error(f"Failed to process task {task.task_id}: {e}")
            return GraphUpdateEvent(
                update_id=str(uuid.uuid4()),
                commit_sha=task.commit_sha,
                repository_path=task.repository_path,
                functions_affected=1,
                processing_time=time.time() - start_time,
                success=False,
                error_message=str(e),
                timestamp=time.time(),
            )

    def start(self, stop_event=None):
        """
        Start consuming analysis tasks.

        Args:
            stop_event: Optional callable returning True to stop
        """
        if not KAFKA_AVAILABLE or self.consumer is None:
            logger.warning("Kafka not available, cannot start consumer")
            return

        self._running = True
        logger.info(f"Starting graph update consumer")
        logger.info(f"Consuming from: {self.input_topic}")
        logger.info(f"Producing to: {self.output_topic}")

        try:
            while self._running:
                if stop_event and stop_event():
                    break

                # Poll for messages
                msg = self.consumer.poll(timeout=1.0)

                if msg is None:
                    continue

                if msg.error():
                    logger.error(f"Consumer error: {msg.error()}")
                    continue

                try:
                    # Begin transaction
                    self.producer.begin_transaction()

                    # Deserialize task
                    task = AnalysisTask.from_json(msg.value().decode("utf-8"))

                    # Process task
                    update_event = self.process_analysis_task(task)

                    # Publish update event
                    self.producer.produce(
                        topic=self.output_topic,
                        key=update_event.update_id.encode("utf-8"),
                        value=update_event.to_json().encode("utf-8"),
                    )

                    # If failed and has retries, send to dead letter queue
                    if not update_event.success and task.retry_count >= 3:
                        self.producer.produce(
                            topic=self.dead_letter_topic,
                            key=task.task_id.encode("utf-8"),
                            value=task.to_json().encode("utf-8"),
                        )
                        logger.warning(f"Sent task {task.task_id} to dead letter queue")

                    # Send offsets to transaction
                    self.producer.send_offsets_to_transaction(
                        self.consumer.position(self.consumer.assignment()),
                        self.consumer.consumer_group_metadata(),
                    )

                    # Commit transaction
                    self.producer.commit_transaction()

                    logger.info(f"Successfully processed task {task.task_id}")

                except Exception as e:
                    logger.error(f"Failed to process message: {e}")
                    # Abort transaction on error
                    self.producer.abort_transaction()

        except KeyboardInterrupt:
            logger.info("Interrupted by user")
        finally:
            self.stop()

    def stop(self):
        """Stop the consumer."""
        self._running = False
        if self.consumer:
            self.consumer.close()
        if self.producer:
            self.producer.flush()
        if self.db:
            self.db.close()

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop()
