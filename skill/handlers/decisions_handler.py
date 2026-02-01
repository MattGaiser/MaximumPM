from __future__ import annotations

"""Handler for the /meetings decisions command."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.query.rag import RAGEngine


def handle_decisions(args: list[str]) -> str:
    """
    Handle the decisions command.

    Usage: /meetings decisions [--topic <topic>] [--date <filter>]
    """
    topic = None
    date_filter = None

    # Parse arguments
    i = 0
    while i < len(args):
        if args[i] == "--topic" and i + 1 < len(args):
            topic = args[i + 1]
            i += 2
        elif args[i] == "--date" and i + 1 < len(args):
            date_filter = args[i + 1]
            i += 2
        else:
            i += 1

    try:
        rag = RAGEngine()
        result = rag.find_decisions(topic=topic, date_filter=date_filter)

        # Format response
        lines = ["## Decisions Found", ""]

        if topic:
            lines.append(f"*Filtered by topic: {topic}*")
        if date_filter:
            lines.append(f"*Date range: {date_filter}*")
        lines.append("")

        lines.append(result["decisions"])

        if result["sources"]:
            lines.append("")
            lines.append("### Sources")
            for source in result["sources"]:
                lines.append(f"- {source['meeting_title']} ({source['meeting_date']})")

        return "\n".join(lines)

    except Exception as e:
        return f"Failed to find decisions: {e}"


if __name__ == "__main__":
    print(handle_decisions(sys.argv[1:]))
