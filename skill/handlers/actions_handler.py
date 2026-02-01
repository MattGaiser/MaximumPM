from __future__ import annotations

"""Handler for the /meetings actions command."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.query.rag import RAGEngine


def handle_actions(args: list[str]) -> str:
    """
    Handle the actions command.

    Usage: /meetings actions [--date <filter>] [--assigned <name>] [--all]
    """
    date_filter = None
    assigned_to = None
    show_all = False

    # Parse arguments
    i = 0
    while i < len(args):
        if args[i] == "--date" and i + 1 < len(args):
            date_filter = args[i + 1]
            i += 2
        elif args[i] == "--assigned" and i + 1 < len(args):
            assigned_to = args[i + 1]
            i += 2
        elif args[i] == "--all":
            show_all = True
            i += 1
        else:
            i += 1

    try:
        rag = RAGEngine()
        items = rag.get_action_items(
            date_filter=date_filter,
            assigned_to=assigned_to,
            pending_only=not show_all,
        )

        if not items:
            msg = "No action items found"
            if date_filter:
                msg += f" for {date_filter}"
            if assigned_to:
                msg += f" assigned to {assigned_to}"
            return msg + "."

        # Format response
        lines = ["## Action Items", ""]

        if not show_all:
            lines.append("*Showing pending items only. Use --all to see completed items.*")
            lines.append("")

        # Group by meeting
        by_meeting: dict[str, list] = {}
        for item in items:
            key = f"{item['meeting_title']} ({item['meeting_date']})"
            if key not in by_meeting:
                by_meeting[key] = []
            by_meeting[key].append(item)

        for meeting, meeting_items in by_meeting.items():
            lines.append(f"### {meeting}")
            for item in meeting_items:
                status = "✅" if item.get("completed") else "⬜"
                assignee = item.get("assigned_to", "Unassigned")
                due = f" (due: {item['due_date']})" if item.get("due_date") else ""
                lines.append(f"- {status} {item['task']} — *{assignee}*{due}")
            lines.append("")

        lines.append(f"*Total: {len(items)} action item(s)*")

        return "\n".join(lines)

    except Exception as e:
        return f"Failed to get action items: {e}"


if __name__ == "__main__":
    print(handle_actions(sys.argv[1:]))
