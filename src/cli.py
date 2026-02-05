from __future__ import annotations

"""Command-line interface for Claude Meetings."""

import sys
from datetime import datetime
from typing import Optional

from rich.console import Console
from rich.table import Table

from .config import config
from .db.sqlite_store import MeetingStore
from .db.vector_store import VectorStore
from .pipeline.sync import SyncPipeline
from .query.rag import RAGEngine
from .query.search import MeetingSearch

console = Console()


def cmd_sync(since: Optional[str] = None, no_enrich: bool = False) -> None:
    """Sync meetings from Recall.ai."""
    since_dt = None
    if since:
        try:
            since_dt = datetime.fromisoformat(since)
        except ValueError:
            console.print(f"[red]Invalid date format: {since}. Use YYYY-MM-DD.[/red]")
            return

    pipeline = SyncPipeline()
    stats = pipeline.sync(since=since_dt, enrich=not no_enrich)

    if stats["errors"] > 0:
        console.print(f"[yellow]Completed with {stats['errors']} error(s)[/yellow]")


def cmd_search(query: str, date_filter: Optional[str] = None, limit: int = 10) -> None:
    """Search meeting transcripts."""
    search = MeetingSearch()

    if date_filter:
        results = search.search_with_date_filter(query, date_filter, limit=limit)
    else:
        results = search.search_transcripts(query, limit=limit)

    if not results:
        console.print(f"[yellow]No results found for: {query}[/yellow]")
        return

    for i, result in enumerate(results, 1):
        chunk = result.chunk
        console.print(f"\n[bold]{i}. {chunk.meeting_title}[/bold]")
        console.print(f"[dim]{chunk.meeting_date} | Score: {result.score:.3f}[/dim]")
        # Truncate for display
        text_preview = chunk.text[:300] + "..." if len(chunk.text) > 300 else chunk.text
        console.print(f"[italic]{text_preview}[/italic]")


def cmd_ask(question: str, date_filter: Optional[str] = None, meeting_id: Optional[str] = None) -> None:
    """Ask a question about meetings."""
    rag = RAGEngine()
    result = rag.ask(question=question, meeting_id=meeting_id, date_filter=date_filter)

    console.print("\n[bold]Answer:[/bold]")
    console.print(result["answer"])

    if result["sources"]:
        console.print("\n[bold]Sources:[/bold]")
        for source in result["sources"]:
            console.print(f"  - {source['meeting_title']} ({source['meeting_date']})")


def cmd_summary(date_filter: str, focus: Optional[str] = None) -> None:
    """Generate a summary for a time period."""
    rag = RAGEngine()
    result = rag.summarize_period(date_filter=date_filter, focus=focus)

    console.print(f"\n[bold]Summary for {result['period']}[/bold]")
    console.print(f"[dim]{result['meetings_included']} meeting(s) included[/dim]\n")
    console.print(result["summary"])


def cmd_list(
    date_filter: Optional[str] = None,
    platform: Optional[str] = None,
    participant: Optional[str] = None,
    limit: int = 20,
) -> None:
    """List meetings."""
    search = MeetingSearch()

    start_date = None
    end_date = None
    if date_filter:
        start_date, end_date = search._parse_date_filter(date_filter)

    meetings = search.search_meetings(
        start_date=start_date,
        end_date=end_date,
        platform=platform,
        participant=participant,
        limit=limit,
    )

    if not meetings:
        if participant:
            console.print(f"[yellow]No meetings found with participant: {participant}[/yellow]")
        else:
            console.print("[yellow]No meetings found.[/yellow]")
        return

    title = f"Meetings with {participant}" if participant else "Meetings"
    table = Table(title=title)
    table.add_column("Date", style="cyan")
    table.add_column("Title", style="bold")
    table.add_column("Duration", style="green")
    table.add_column("Platform")
    table.add_column("ID", style="dim")

    for meeting in meetings:
        duration = f"{meeting.duration_minutes}m" if meeting.duration_minutes else "-"
        table.add_row(
            str(meeting.meeting_date),
            meeting.title[:40] + "..." if len(meeting.title) > 40 else meeting.title,
            duration,
            meeting.platform,
            meeting.id[:8] + "...",
        )

    console.print(table)


def cmd_actions(date_filter: Optional[str] = None, assigned_to: Optional[str] = None, show_all: bool = False) -> None:
    """List action items."""
    rag = RAGEngine()
    items = rag.get_action_items(
        date_filter=date_filter,
        assigned_to=assigned_to,
        pending_only=not show_all,
    )

    if not items:
        console.print("[yellow]No action items found.[/yellow]")
        return

    table = Table(title="Action Items")
    table.add_column("Status", width=3)
    table.add_column("Task")
    table.add_column("Assigned To", style="cyan")
    table.add_column("Meeting", style="dim")
    table.add_column("Date")

    for item in items:
        status = "✅" if item.get("completed") else "⬜"
        table.add_row(
            status,
            item["task"][:50] + "..." if len(item["task"]) > 50 else item["task"],
            item.get("assigned_to", "Unassigned"),
            item["meeting_title"][:30] + "..." if len(item["meeting_title"]) > 30 else item["meeting_title"],
            item["meeting_date"],
        )

    console.print(table)


def cmd_participants(limit: int = 30) -> None:
    """List all meeting participants."""
    search = MeetingSearch()

    participants = search.list_participants(limit=limit)

    if not participants:
        console.print("[yellow]No participants found. Try syncing some meetings first.[/yellow]")
        return

    table = Table(title="Meeting Participants")
    table.add_column("Name", style="bold")
    table.add_column("Meetings", style="cyan", justify="right")

    for p in participants:
        table.add_row(p["name"], str(p["meeting_count"]))

    console.print(table)
    console.print(f"\n[dim]Showing top {len(participants)} participants by meeting count[/dim]")


def cmd_migrate() -> None:
    """Migrate legacy transcripts to organized structure."""
    from .db.transcript_store import TranscriptStore

    console.print("[blue]Migrating legacy transcripts to organized structure...[/blue]")

    store = TranscriptStore()
    count = store.migrate_legacy_transcripts()

    if count > 0:
        console.print(f"[green]Migrated {count} transcript(s) to date-based structure.[/green]")
    else:
        console.print("[yellow]No legacy transcripts found to migrate.[/yellow]")


def cmd_stats() -> None:
    """Show database statistics."""
    meeting_store = MeetingStore()
    vector_store = VectorStore()

    meeting_stats = meeting_store.stats()
    vector_stats = vector_store.stats()
    last_sync = meeting_store.get_last_sync_time()

    console.print("\n[bold]Meeting Database Statistics[/bold]\n")

    console.print(f"Total meetings: [green]{meeting_stats['total_meetings']}[/green]")
    console.print(f"Last 7 days: [green]{meeting_stats['meetings_last_7_days']}[/green]")

    if meeting_stats['by_platform']:
        console.print("\nBy platform:")
        for platform, count in meeting_stats['by_platform'].items():
            console.print(f"  {platform}: {count}")

    console.print(f"\nVector store chunks: [green]{vector_stats['total_chunks']}[/green]")
    console.print(f"Meetings indexed: [green]{vector_stats['unique_meetings']}[/green]")

    if last_sync:
        console.print(f"\nLast sync: {last_sync.strftime('%Y-%m-%d %H:%M:%S')} UTC")
    else:
        console.print("\nLast sync: [yellow]Never[/yellow]")


def cmd_check_config() -> None:
    """Check configuration and required credentials."""
    console.print("\n[bold]Configuration Check[/bold]\n")

    missing = config.validate_required()

    # Check Recall
    if config.recall_api_key:
        console.print("[green]✓[/green] RECALL_API_KEY configured")
        console.print(f"  Region: {config.recall_region}")
    else:
        console.print("[red]✗[/red] RECALL_API_KEY missing")

    # Check OpenAI
    if config.openai_api_key:
        console.print("[green]✓[/green] OPENAI_API_KEY configured")
    else:
        console.print("[red]✗[/red] OPENAI_API_KEY missing (required for embeddings)")

    # Check Anthropic
    if config.anthropic_api_key:
        console.print("[green]✓[/green] ANTHROPIC_API_KEY configured")
    else:
        console.print("[yellow]![/yellow] ANTHROPIC_API_KEY missing (optional, for enrichment)")

    # Check data directories
    console.print(f"\nData directory: {config.data_dir}")
    console.print(f"SQLite DB: {config.sqlite_db_path}")
    console.print(f"Vector DB: {config.vector_db_path}")
    console.print(f"Transcripts: {config.transcripts_path}")

    if missing:
        console.print(f"\n[red]Missing required configuration: {', '.join(missing)}[/red]")
        console.print("Copy .env.example to .env and fill in the values.")
        sys.exit(1)


def cmd_daemon(action: str, interval: int = 30) -> None:
    """Manage the background sync daemon."""
    from .daemon import (
        run_daemon,
        start_daemon_background,
        stop_daemon,
        get_daemon_status,
    )

    if action == "start":
        success, message = start_daemon_background(interval_minutes=interval)
        if success:
            console.print(f"[green]✓[/green] {message}")
            console.print(f"  Log file: {config.data_dir}/daemon.log")
        else:
            console.print(f"[red]✗[/red] {message}")
            sys.exit(1)

    elif action == "stop":
        success, message = stop_daemon()
        if success:
            console.print(f"[green]✓[/green] {message}")
        else:
            console.print(f"[yellow]![/yellow] {message}")

    elif action == "status":
        status = get_daemon_status()
        console.print("\n[bold]Daemon Status[/bold]\n")

        if status["running"]:
            console.print(f"[green]● Running[/green] (PID {status['pid']})")
        else:
            console.print("[dim]○ Not running[/dim]")

        if status.get("last_sync"):
            console.print(f"  Last sync: {status['last_sync']}")
        if status.get("next_sync") and status["running"]:
            console.print(f"  Next sync: {status['next_sync']}")
        console.print(f"  Log file: {status['log_file']}")

    elif action == "run":
        # Run in foreground (blocking)
        console.print(f"[bold]Starting daemon in foreground (Ctrl+C to stop)[/bold]")
        console.print(f"Sync interval: {interval} minutes\n")
        run_daemon(interval_minutes=interval)

    else:
        console.print(f"[red]Unknown daemon action: {action}[/red]")
        console.print("Use: start, stop, status, or run")
        sys.exit(1)


def main() -> None:
    """Main CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Claude Meetings - AI-powered meeting transcript management",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # sync command
    sync_parser = subparsers.add_parser("sync", help="Sync meetings from Recall.ai")
    sync_parser.add_argument("--since", help="Only sync meetings after this date (YYYY-MM-DD)")
    sync_parser.add_argument("--no-enrich", action="store_true", help="Skip enrichment")

    # search command
    search_parser = subparsers.add_parser("search", help="Search meeting transcripts")
    search_parser.add_argument("query", nargs="+", help="Search query")
    search_parser.add_argument("--date", dest="date_filter", help="Date filter")
    search_parser.add_argument("--limit", type=int, default=10, help="Max results")

    # ask command
    ask_parser = subparsers.add_parser("ask", help="Ask a question about meetings")
    ask_parser.add_argument("question", nargs="+", help="Question to ask")
    ask_parser.add_argument("--date", dest="date_filter", help="Date filter")
    ask_parser.add_argument("--meeting", dest="meeting_id", help="Specific meeting ID")

    # summary command
    summary_parser = subparsers.add_parser("summary", help="Generate period summary")
    summary_parser.add_argument("date_filter", help="Date filter (e.g., 'this week')")
    summary_parser.add_argument("--focus", help="Focus topic")

    # list command
    list_parser = subparsers.add_parser("list", help="List meetings")
    list_parser.add_argument("--date", dest="date_filter", help="Date filter")
    list_parser.add_argument("--platform", help="Filter by platform")
    list_parser.add_argument("--participant", help="Filter by participant name")
    list_parser.add_argument("--limit", type=int, default=20, help="Max results")

    # participants command
    participants_parser = subparsers.add_parser("participants", help="List meeting participants")
    participants_parser.add_argument("--limit", type=int, default=30, help="Max results")

    # actions command
    actions_parser = subparsers.add_parser("actions", help="List action items")
    actions_parser.add_argument("--date", dest="date_filter", help="Date filter")
    actions_parser.add_argument("--assigned", dest="assigned_to", help="Filter by assignee")
    actions_parser.add_argument("--all", dest="show_all", action="store_true", help="Include completed")

    # stats command
    subparsers.add_parser("stats", help="Show database statistics")

    # check command
    subparsers.add_parser("check", help="Check configuration")

    # migrate command
    subparsers.add_parser("migrate", help="Migrate legacy transcripts to organized structure")

    # daemon command
    daemon_parser = subparsers.add_parser("daemon", help="Manage background sync daemon")
    daemon_parser.add_argument(
        "action",
        nargs="?",
        default="status",
        choices=["start", "stop", "status", "run"],
        help="Daemon action (default: status)"
    )
    daemon_parser.add_argument(
        "--interval",
        type=int,
        default=60,
        help="Sync interval in minutes (default: 60, syncs at :05 past each hour)"
    )

    args = parser.parse_args()

    if args.command == "sync":
        cmd_check_config()
        cmd_sync(since=args.since, no_enrich=args.no_enrich)
    elif args.command == "search":
        cmd_search(" ".join(args.query), date_filter=args.date_filter, limit=args.limit)
    elif args.command == "ask":
        cmd_ask(" ".join(args.question), date_filter=args.date_filter, meeting_id=args.meeting_id)
    elif args.command == "summary":
        cmd_summary(args.date_filter, focus=args.focus)
    elif args.command == "list":
        cmd_list(date_filter=args.date_filter, platform=args.platform, participant=args.participant, limit=args.limit)
    elif args.command == "participants":
        cmd_participants(limit=args.limit)
    elif args.command == "actions":
        cmd_actions(date_filter=args.date_filter, assigned_to=args.assigned_to, show_all=args.show_all)
    elif args.command == "stats":
        cmd_stats()
    elif args.command == "check":
        cmd_check_config()
    elif args.command == "migrate":
        cmd_migrate()
    elif args.command == "daemon":
        cmd_daemon(action=args.action, interval=args.interval)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
