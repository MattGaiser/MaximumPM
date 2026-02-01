from __future__ import annotations

"""Handler for the /meetings participants command."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.query.search import MeetingSearch


def handle_participants(args: list[str]) -> str:
    """
    Handle the participants command.

    Usage: /meetings participants [--limit N]
    """
    limit = 30

    # Parse arguments
    i = 0
    while i < len(args):
        if args[i] == "--limit" and i + 1 < len(args):
            try:
                limit = int(args[i + 1])
            except ValueError:
                pass
            i += 2
        else:
            i += 1

    try:
        search = MeetingSearch()
        participants = search.list_participants(limit=limit)

        if not participants:
            return "No participants found. Try syncing some meetings first with `/meetings sync`."

        lines = ["## Meeting Participants", ""]
        lines.append("| Name | Meetings |")
        lines.append("|------|----------|")

        for p in participants:
            lines.append(f"| {p['name']} | {p['meeting_count']} |")

        lines.append("")
        lines.append(f"*Showing top {len(participants)} participants by meeting count*")
        lines.append("")
        lines.append("**Tip:** Use `/meetings list --participant \"Name\"` to see meetings with a specific person.")

        return "\n".join(lines)

    except Exception as e:
        return f"Failed to list participants: {e}"


if __name__ == "__main__":
    print(handle_participants(sys.argv[1:]))
