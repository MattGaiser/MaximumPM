from __future__ import annotations

"""Handler for the /meetings sync command."""

import sys
from datetime import datetime
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.pipeline.sync import SyncPipeline


def handle_sync(args: list[str]) -> str:
    """
    Handle the sync command.

    Usage: /meetings sync [--since YYYY-MM-DD] [--no-enrich]
    """
    since = None
    enrich = True

    # Parse arguments
    i = 0
    while i < len(args):
        if args[i] == "--since" and i + 1 < len(args):
            try:
                since = datetime.fromisoformat(args[i + 1])
            except ValueError:
                return f"Invalid date format: {args[i + 1]}. Use YYYY-MM-DD."
            i += 2
        elif args[i] == "--no-enrich":
            enrich = False
            i += 1
        else:
            i += 1

    try:
        pipeline = SyncPipeline()
        stats = pipeline.sync(since=since, enrich=enrich, verbose=True)

        # Format response
        lines = ["## Sync Complete", ""]

        if stats["synced"] > 0:
            lines.append(f"- **{stats['synced']}** meeting(s) synced")
        if stats["skipped"] > 0:
            lines.append(f"- **{stats['skipped']}** meeting(s) already synced (skipped)")
        if stats["errors"] > 0:
            lines.append(f"- **{stats['errors']}** error(s)")
            for error in stats["error_details"][:3]:
                lines.append(f"  - Bot {error['bot_id']}: {error['error']}")

        if stats["synced"] == 0 and stats["skipped"] == 0:
            lines.append("No new meetings found.")

        return "\n".join(lines)

    except Exception as e:
        return f"Sync failed: {e}"


if __name__ == "__main__":
    # Allow running directly for testing
    import sys
    print(handle_sync(sys.argv[1:]))
