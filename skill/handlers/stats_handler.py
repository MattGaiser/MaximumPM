from __future__ import annotations

"""Handler for the /meetings stats command."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.db.sqlite_store import MeetingStore
from src.db.vector_store import VectorStore


def handle_stats(args: list[str]) -> str:
    """
    Handle the stats command.

    Usage: /meetings stats
    """
    try:
        meeting_store = MeetingStore()
        vector_store = VectorStore()

        meeting_stats = meeting_store.stats()
        vector_stats = vector_store.stats()

        last_sync = meeting_store.get_last_sync_time()

        # Format response
        lines = ["## Meeting Database Statistics", ""]

        lines.append("### Meetings")
        lines.append(f"- **Total meetings:** {meeting_stats['total_meetings']}")
        lines.append(f"- **Last 7 days:** {meeting_stats['meetings_last_7_days']}")
        lines.append("")

        if meeting_stats['by_platform']:
            lines.append("### By Platform")
            for platform, count in meeting_stats['by_platform'].items():
                icon = {
                    "zoom": "📹",
                    "google_meet": "📞",
                    "teams": "👥",
                    "webex": "🌐",
                }.get(platform, "📅")
                lines.append(f"- {icon} {platform}: {count}")
            lines.append("")

        lines.append("### Vector Store")
        lines.append(f"- **Total chunks:** {vector_stats['total_chunks']}")
        lines.append(f"- **Meetings indexed:** {vector_stats['unique_meetings']}")
        lines.append("")

        lines.append("### Sync Status")
        if last_sync:
            lines.append(f"- **Last sync:** {last_sync.strftime('%Y-%m-%d %H:%M:%S')} UTC")
        else:
            lines.append("- **Last sync:** Never")

        return "\n".join(lines)

    except Exception as e:
        return f"Failed to get stats: {e}"


if __name__ == "__main__":
    print(handle_stats(sys.argv[1:]))
