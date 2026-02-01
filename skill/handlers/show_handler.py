from __future__ import annotations

"""Handler for the /meetings show command."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.query.search import MeetingSearch


def handle_show(args: list[str]) -> str:
    """
    Handle the show command.

    Usage: /meetings show <meeting_id>
    """
    if not args:
        return "Usage: /meetings show <meeting_id>\n\nUse `/meetings list` to find meeting IDs."

    meeting_id = args[0]

    try:
        search = MeetingSearch()
        context = search.get_meeting_context(meeting_id, include_chunks=True)

        meeting = context["meeting"]
        chunks = context.get("chunks", [])

        # Format response
        lines = [f"## {meeting.title}", ""]

        # Metadata
        lines.append("### Details")
        lines.append(f"- **Date:** {meeting.meeting_date}")
        lines.append(f"- **Platform:** {meeting.platform}")
        if meeting.duration_minutes:
            lines.append(f"- **Duration:** {meeting.duration_minutes} minutes")
        if meeting.participants:
            lines.append(f"- **Participants:** {', '.join(meeting.participants)}")
        lines.append("")

        # Summary
        if meeting.summary:
            lines.append("### Summary")
            lines.append(meeting.summary)
            lines.append("")

        # Topics
        if meeting.topics:
            lines.append("### Topics Discussed")
            for topic in meeting.topics:
                lines.append(f"- {topic}")
            lines.append("")

        # Action Items
        if meeting.action_items:
            lines.append("### Action Items")
            for item in meeting.action_items:
                status = "✅" if item.get("completed") else "⬜"
                assignee = item.get("assigned_to", "Unassigned")
                lines.append(f"- {status} {item['task']} — *{assignee}*")
            lines.append("")

        # Transcript chunks summary
        if chunks:
            lines.append("### Transcript")
            lines.append(f"*{len(chunks)} segments available*")
            lines.append("")
            # Show first chunk as preview
            if chunks:
                preview = chunks[0].text[:500] + "..." if len(chunks[0].text) > 500 else chunks[0].text
                lines.append(f"> {preview}")

        lines.append("")
        lines.append(f"`Meeting ID: {meeting.id}`")
        lines.append(f"`Recall Bot ID: {meeting.recall_bot_id}`")

        return "\n".join(lines)

    except ValueError as e:
        return str(e)
    except Exception as e:
        return f"Failed to show meeting: {e}"


if __name__ == "__main__":
    print(handle_show(sys.argv[1:]))
