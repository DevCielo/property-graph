"""
CPG Service CLI

Command-line interface for the incremental update service.
"""

import argparse
import json
import sys
from pathlib import Path

from property_graph_engine.service.orchestrator import CPGOrchestrator


def cmd_start(args):
    """Start the CPG service."""
    # Resolve paths
    repo_path = Path(args.repo).resolve()
    db_path = Path(args.db) if args.db else repo_path / ".cpg" / "graph.db"
    state_db_path = Path(args.state_db) if args.state_db else repo_path / ".cpg" / "state.db"

    # Create directories
    db_path.parent.mkdir(parents=True, exist_ok=True)
    state_db_path.parent.mkdir(parents=True, exist_ok=True)

    # Create orchestrator
    orchestrator = CPGOrchestrator(
        repo_path=str(repo_path),
        db_path=str(db_path),
        state_db_path=str(state_db_path),
        poll_interval=args.poll_interval,
    )

    # Start service
    try:
        orchestrator.start()
    except KeyboardInterrupt:
        print("\nShutting down...")
        orchestrator.stop()


def cmd_status(args):
    """Show service status."""
    repo_path = Path(args.repo).resolve()
    db_path = Path(args.db) if args.db else repo_path / ".cpg" / "graph.db"
    state_db_path = Path(args.state_db) if args.state_db else repo_path / ".cpg" / "state.db"

    # Check if databases exist
    if not state_db_path.exists():
        print("❌ Service not initialized (state database not found)")
        return

    # Create orchestrator (won't start watching)
    orchestrator = CPGOrchestrator(
        repo_path=str(repo_path),
        db_path=str(db_path),
        state_db_path=str(state_db_path),
    )

    # Get statistics
    stats = orchestrator.state_manager.get_statistics()

    print("📊 CPG Service Status")
    print("=" * 60)
    print(f"Repository: {repo_path}")
    print(f"Database: {db_path}")
    print()
    print(f"Commits processed: {stats['commits_processed']}")
    print(f"Commits failed: {stats['commits_failed']}")
    print(f"Commits pending: {stats['commits_pending']}")
    print()
    print(f"Avg processing time: {stats['avg_processing_time']:.3f}s")
    print(f"Max processing time: {stats['max_processing_time']:.3f}s")
    print(f"Min processing time: {stats['min_processing_time']:.3f}s")
    print()
    print(f"Total nodes updated: {stats['total_nodes_updated']}")
    print(f"Total edges updated: {stats['total_edges_updated']}")
    print(f"Total functions affected: {stats['total_functions_affected']}")

    orchestrator.state_manager.close()


def cmd_logs(args):
    """Show audit logs."""
    repo_path = Path(args.repo).resolve()
    state_db_path = Path(args.state_db) if args.state_db else repo_path / ".cpg" / "state.db"

    if not state_db_path.exists():
        print("❌ Service not initialized (state database not found)")
        return

    # Create orchestrator
    orchestrator = CPGOrchestrator(
        repo_path=str(repo_path),
        db_path="dummy",  # Not needed for logs
        state_db_path=str(state_db_path),
    )

    # Get logs
    logs = orchestrator.get_audit_log(limit=args.limit)

    print(f"📜 Audit Log (last {len(logs)} entries)")
    print("=" * 80)

    for entry in logs:
        timestamp = entry["timestamp"]
        event_type = entry["event_type"]
        commit_sha = entry["commit_sha"] or "N/A"
        message = entry["message"]

        print(f"{event_type:20s} | {commit_sha[:8]:8s} | {message}")

    orchestrator.state_manager.close()


def cmd_retry(args):
    """Retry failed commits."""
    repo_path = Path(args.repo).resolve()
    db_path = Path(args.db) if args.db else repo_path / ".cpg" / "graph.db"
    state_db_path = Path(args.state_db) if args.state_db else repo_path / ".cpg" / "state.db"

    if not state_db_path.exists():
        print("❌ Service not initialized (state database not found)")
        return

    # Create orchestrator
    orchestrator = CPGOrchestrator(
        repo_path=str(repo_path),
        db_path=str(db_path),
        state_db_path=str(state_db_path),
    )

    # Retry failed commits
    orchestrator.retry_failed_commits(max_retries=args.max_retries)

    orchestrator.state_manager.close()


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="CPG Incremental Update Service",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # start command
    start_parser = subparsers.add_parser("start", help="Start the CPG service")
    start_parser.add_argument("--repo", required=True, help="Path to Git repository")
    start_parser.add_argument("--db", help="Path to graph database (default: repo/.cpg/graph.db)")
    start_parser.add_argument(
        "--state-db", help="Path to state database (default: repo/.cpg/state.db)"
    )
    start_parser.add_argument(
        "--poll-interval",
        type=float,
        default=5.0,
        help="Seconds between Git polls (default: 5.0)",
    )
    start_parser.set_defaults(func=cmd_start)

    # status command
    status_parser = subparsers.add_parser("status", help="Show service status")
    status_parser.add_argument("--repo", required=True, help="Path to Git repository")
    status_parser.add_argument("--db", help="Path to graph database")
    status_parser.add_argument("--state-db", help="Path to state database")
    status_parser.set_defaults(func=cmd_status)

    # logs command
    logs_parser = subparsers.add_parser("logs", help="Show audit logs")
    logs_parser.add_argument("--repo", required=True, help="Path to Git repository")
    logs_parser.add_argument("--state-db", help="Path to state database")
    logs_parser.add_argument("--limit", type=int, default=50, help="Number of log entries (default: 50)")
    logs_parser.set_defaults(func=cmd_logs)

    # retry command
    retry_parser = subparsers.add_parser("retry", help="Retry failed commits")
    retry_parser.add_argument("--repo", required=True, help="Path to Git repository")
    retry_parser.add_argument("--db", help="Path to graph database")
    retry_parser.add_argument("--state-db", help="Path to state database")
    retry_parser.add_argument(
        "--max-retries", type=int, default=10, help="Max commits to retry (default: 10)"
    )
    retry_parser.set_defaults(func=cmd_retry)

    # Parse arguments
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    # Execute command
    args.func(args)


if __name__ == "__main__":
    main()
