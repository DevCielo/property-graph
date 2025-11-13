"""
Change Detection Stream Processor

Consumes commit events, runs change detection (Mini-Project 3A),
and emits analysis tasks for affected functions.
"""

import logging
import time
import uuid
from typing import Optional

from property_graph_engine.changes import ChangeDetector
from property_graph_engine.streaming.events import AnalysisTask, CommitEvent

# Try to import confluent_kafka
try:
    from confluent_kafka import Consumer as KafkaConsumer
    from confluent_kafka import Producer as KafkaProducer
    from confluent_kafka import KafkaException

    KAFKA_AVAILABLE = True
except ImportError:
    KAFKA_AVAILABLE = False
    KafkaConsumer = None
    KafkaProducer = None
    KafkaException = Exception

logger = logging.getLogger(__name__)


class ChangeDetectionProcessor:
    """
    Stream processor that:
    1. Consumes commit events from 'code-commits' topic
    2. Runs change detection (Mini-Project 3A)
    3. Emits analysis tasks to 'analysis-tasks' topic (one per affected function)
    """

    def __init__(
        self,
        bootstrap_servers: str = "localhost:9092",
        input_topic: str = "code-commits",
        output_topic: str = "analysis-tasks",
        consumer_group: str = "change-detection-processor",
        enable_transactions: bool = True,
    ):
        """
        Initialize stream processor.

        Args:
            bootstrap_servers: Kafka bootstrap servers
            input_topic: Topic to consume commit events from
            output_topic: Topic to produce analysis tasks to
            consumer_group: Kafka consumer group ID
            enable_transactions: Enable exactly-once semantics
        """
        self.input_topic = input_topic
        self.output_topic = output_topic
        self._running = False

        # Consumer configuration
        consumer_config = {
            "bootstrap.servers": bootstrap_servers,
            "group.id": consumer_group,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,  # Manual commit for exactly-once
            "max.poll.interval.ms": 300000,  # 5 minutes
            "session.timeout.ms": 45000,
        }

        # Producer configuration
        producer_config = {
            "bootstrap.servers": bootstrap_servers,
            "client.id": f"change-detector-{consumer_group}",
            "acks": "all",
            "enable.idempotence": True,
            "retries": 10,
        }

        if enable_transactions:
            producer_config["transactional.id"] = f"change-detector-{int(time.time())}"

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

        # Change detector (lazy initialized per repo)
        self.detectors = {}  # repo_path -> ChangeDetector

    def get_detector(self, repo_path: str) -> ChangeDetector:
        """Get or create change detector for a repository."""
        if repo_path not in self.detectors:
            self.detectors[repo_path] = ChangeDetector(repo_path)
        return self.detectors[repo_path]

    def process_commit_event(self, event: CommitEvent) -> list:
        """
        Process a commit event and generate analysis tasks.

        Args:
            event: CommitEvent to process

        Returns:
            List of AnalysisTask objects
        """
        logger.info(f"Processing commit: {event.commit_sha[:8]}")

        try:
            # Run change detection
            detector = self.get_detector(event.repository_path)
            changeset = detector.analyze_commit(event.commit_sha)

            # Create analysis tasks for each affected function
            tasks = []
            for func_change in changeset.affected_functions:
                task = AnalysisTask(
                    task_id=str(uuid.uuid4()),
                    commit_sha=event.commit_sha,
                    repository_path=event.repository_path,
                    file_path=func_change.file_path,
                    function_name=func_change.name,
                    function_id=func_change.function_id,
                    change_type=func_change.change_type.value,
                    old_signature=func_change.old_signature,
                    new_signature=func_change.new_signature,
                    signature_changed=func_change.signature_changed,
                    timestamp=time.time(),
                )
                tasks.append(task)

            logger.info(f"Generated {len(tasks)} analysis tasks for commit {event.commit_sha[:8]}")
            return tasks

        except Exception as e:
            logger.error(f"Failed to process commit {event.commit_sha[:8]}: {e}")
            return []

    def start(self, stop_event=None):
        """
        Start processing commit events.

        Args:
            stop_event: Optional callable returning True to stop
        """
        if not KAFKA_AVAILABLE or self.consumer is None:
            logger.warning("Kafka not available, cannot start processor")
            return

        self._running = True
        logger.info(f"Starting change detection processor")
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

                    # Deserialize commit event
                    event = CommitEvent.from_json(msg.value().decode("utf-8"))

                    # Process event and generate tasks
                    tasks = self.process_commit_event(event)

                    # Publish tasks
                    for task in tasks:
                        self.producer.produce(
                            topic=self.output_topic,
                            key=task.task_id.encode("utf-8"),
                            value=task.to_json().encode("utf-8"),
                        )

                    # Send offsets to transaction
                    self.producer.send_offsets_to_transaction(
                        self.consumer.position(self.consumer.assignment()),
                        self.consumer.consumer_group_metadata(),
                    )

                    # Commit transaction
                    self.producer.commit_transaction()

                    logger.info(f"Successfully processed commit {event.commit_sha[:8]}")

                except Exception as e:
                    logger.error(f"Failed to process message: {e}")
                    # Abort transaction on error
                    self.producer.abort_transaction()

        except KeyboardInterrupt:
            logger.info("Interrupted by user")
        finally:
            self.stop()

    def stop(self):
        """Stop the processor."""
        self._running = False
        if self.consumer:
            self.consumer.close()
        if self.producer:
            self.producer.flush()

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop()
