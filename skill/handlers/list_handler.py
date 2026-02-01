from __future__ import annotations

"""Handler for the /meetings list command."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.query.search import MeetingSearch


def handle_list(args: list[str]) -> str:
    """
    Handle the list command.

    Usage: /meetings list [--date <filter>] [--platform <platform>] [--participant <name>] [--limit N]
    """
    date_filter = None
    platform = None
    participant = None
    limit = 20

    # Parse arguments
    i = 0
    while i < len(args):
        if args[i] == "--date" and i + 1 < len(args):
            date_filter = args[i + 1]
            i += 2
        elif args[i] == "--platform" and i + 1 < len(args):
            platform = args[i + 1]
            i += 2
        elif args[i] == "--participant" and i + 1 < len(args):
            participant = args[i + 1]
            i += 2
        elif args[i] == "--limit" and i + 1 < len(args):
            try:
                limit = int(args[i + 1])
            except ValueError:
                pass
            i += 2
        else:
            i += 1

    try:
        search = MeetingSearch()

        # Parse date filter if provided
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
            msg = "No meetings found"
            if date_filter:
                msg += f" for {date_filter}"
            if participant:
                msg += f" with participant '{participant}'"
            return msg + "."

        # Format response
        title = f"## Meetings with {participant}" if participant else "## Recent Meetings"
        lines = [title, ""]

        for meeting in meetings:
            duration = f"{meeting.duration_minutes}min" if meeting.duration_minutes else "?"
            platform_icon = {
                "zoom": "📹",
                "google_meet": "📞",
                "teams": "👥",
                "webex": "🌐",
            }.get(meeting.platform, "📅")

            lines.append(f"### {platform_icon} {meeting.title}")
            lines.append(f"*{meeting.meeting_date} | {duration} | {meeting.platform}*")

            if meeting.participants:
                lines.append(f"Participants: {', '.join(meeting.participants[:5])}")
                if len(meeting.participants) > 5:
                    lines.append(f"  +{len(meeting.participants) - 5} more")

            if meeting.summary:
                # Show first line of summary
                first_line = meeting.summary.split("\n")[0]
                lines.append(f"> {first_line}")

            lines.append(f"`ID: {meeting.id}`")
            lines.append("")

        lines.append(f"*Showing {len(meetings)} meeting(s)*")

        return "\n".join(lines)

    except Exception as e:
        return f"Failed to list meetings: {e}"


if __name__ == "__main__":
    print(handle_list(sys.argv[1:]))
