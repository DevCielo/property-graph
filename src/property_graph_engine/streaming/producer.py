"""
Commit Event Producer

Watches Git repository and emits commit events to Kafka.
Replaces polling-based watcher from Integration 3.
"""

import logging
import subprocess
import time
from pathlib import Path
from typing import List, Optional

from property_graph_engine.streaming.events import CommitEvent

# Try to import confluent_kafka, but make it optional for testing
try:
    from confluent_kafka import Producer as KafkaProducer
    from confluent_kafka import KafkaException

    KAFKA_AVAILABLE = True
except ImportError:
    KAFKA_AVAILABLE = False
    KafkaProducer = None
    KafkaException = Exception

logger = logging.getLogger(__name__)


class CommitProducer:
    """
    Produces commit events to Kafka when new commits are detected.

    Watches a Git repository and publishes CommitEvent messages
    to the 'code-commits' topic.
    """

    def __init__(
        self,
        repo_path: str,
        bootstrap_servers: str = "localhost:9092",
        topic: str = "code-commits",
        poll_interval: float = 5.0,
        enable_transactions: bool = True,
    ):
        """
        Initialize commit producer.

        Args:
            repo_path: Path to Git repository
            bootstrap_servers: Kafka bootstrap servers
            topic: Kafka topic name
            poll_interval: Seconds between Git polls
            enable_transactions: Enable exactly-once semantics
        """
        self.repo_path = Path(repo_path)
        self.topic = topic
        self.poll_interval = poll_interval
        self.last_commit: Optional[str] = None
        self._running = False

        # Kafka producer configuration
        config = {
            "bootstrap.servers": bootstrap_servers,
            "client.id": f"cpg-producer-{self.repo_path.name}",
            "acks": "all",  # Wait for all replicas
            "enable.idempotence": True,  # Exactly-once within partition
            "max.in.flight.requests.per.connection": 5,
            "retries": 10,
            "delivery.timeout.ms": 30000,
        }

        if enable_transactions:
            config["transactional.id"] = f"cpg-producer-{self.repo_path.name}-{int(time.time())}"

        if KAFKA_AVAILABLE:
            self.producer = KafkaProducer(config)
            if enable_transactions:
                self.producer.init_transactions()
        else:
            self.producer = None
            logger.warning("Kafka not available, running in mock mode")

    def get_current_commit(self) -> Optional[str]:
        """Get current HEAD commit SHA."""
        try:
            result = subprocess.run(
                ["git", "-C", str(self.repo_path), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                check=True,
            )
            return result.stdout.strip()
        except subprocess.CalledProcessError:
            return None

    def get_new_commits(self, since_commit: Optional[str] = None) -> List[str]:
        """Get list of new commits since the given commit."""
        try:
            if since_commit:
                result = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(self.repo_path),
                        "rev-list",
                        "--reverse",
                        f"{since_commit}..HEAD",
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                )
            else:
                result = subprocess.run(
                    ["git", "-C", str(self.repo_path), "rev-list", "--reverse", "HEAD"],
                    capture_output=True,
                    text=True,
                    check=True,
                )

            commits = result.stdout.strip().split("\n")
            return [c for c in commits if c]

        except subprocess.CalledProcessError:
            return []

    def get_commit_info(self, commit_sha: str) -> CommitEvent:
        """Extract commit information and create event."""
        try:
            # Get commit message
            result = subprocess.run(
                ["git", "-C", str(self.repo_path), "log", "-1", "--format=%B", commit_sha],
                capture_output=True,
                text=True,
                check=True,
            )
            message = result.stdout.strip()

            # Get author
            result = subprocess.run(
                ["git", "-C", str(self.repo_path), "log", "-1", "--format=%an <%ae>", commit_sha],
                capture_output=True,
                text=True,
                check=True,
            )
            author = result.stdout.strip()

            # Get timestamp
            result = subprocess.run(
                ["git", "-C", str(self.repo_path), "log", "-1", "--format=%ct", commit_sha],
                capture_output=True,
                text=True,
                check=True,
            )
            timestamp = float(result.stdout.strip())

            # Get changed files
            # Use --root to handle initial commits properly
            result = subprocess.run(
                [
                    "git",
                    "-C",
                    str(self.repo_path),
                    "diff-tree",
                    "--no-commit-id",
                    "--name-only",
                    "--root",  # Shows files in initial commit
                    "-r",
                    commit_sha,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            changed_files = [f for f in result.stdout.strip().split("\n") if f]

            return CommitEvent(
                commit_sha=commit_sha,
                repository_path=str(self.repo_path),
                timestamp=timestamp,
                author=author,
                message=message,
                changed_files=changed_files,
            )

        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to get commit info for {commit_sha}: {e}")
            return CommitEvent(
                commit_sha=commit_sha,
                repository_path=str(self.repo_path),
                timestamp=time.time(),
                author="Unknown",
                message="Unknown",
                changed_files=[],
            )

    def publish_event(self, event: CommitEvent):
        """
        Publish commit event to Kafka.

        Args:
            event: CommitEvent to publish
        """
        if not KAFKA_AVAILABLE or self.producer is None:
            logger.info(f"[MOCK] Would publish: {event.commit_sha[:8]} to {self.topic}")
            return

        try:
            # Serialize event
            key = event.commit_sha.encode("utf-8")
            value = event.to_json().encode("utf-8")

            # Publish to Kafka
            self.producer.produce(
                topic=self.topic,
                key=key,
                value=value,
                callback=self._delivery_callback,
            )

            # Flush to ensure delivery
            self.producer.flush(timeout=10)

            logger.info(f"Published commit event: {event.commit_sha[:8]}")

        except Exception as e:
            logger.error(f"Failed to publish event: {e}")
            raise

    def _delivery_callback(self, err, msg):
        """Callback for message delivery confirmation."""
        if err:
            logger.error(f"Message delivery failed: {err}")
        else:
            logger.debug(f"Message delivered to {msg.topic()} [{msg.partition()}]")

    def start(self, stop_event=None):
        """
        Start watching repository and publishing events.

        Args:
            stop_event: Optional callable returning True to stop
        """
        self._running = True
        self.last_commit = self.get_current_commit()

        logger.info(f"Starting commit producer for {self.repo_path}")
        logger.info(f"Current commit: {self.last_commit}")
        logger.info(f"Publishing to topic: {self.topic}")

        while self._running:
            if stop_event and stop_event():
                break

            # Check for new commits
            new_commits = self.get_new_commits(self.last_commit)

            # Process each new commit
            for commit_sha in new_commits:
                logger.info(f"New commit detected: {commit_sha[:8]}")

                # Get commit information
                event = self.get_commit_info(commit_sha)

                # Publish to Kafka
                self.publish_event(event)

                # Update last processed
                self.last_commit = commit_sha

            # Wait before next poll
            time.sleep(self.poll_interval)

    def stop(self):
        """Stop the producer."""
        self._running = False
        if self.producer:
            self.producer.flush()

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop()
