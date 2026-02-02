from __future__ import annotations

"""Handler for the /meetings summary command."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.query.rag import RAGEngine


def handle_summary(args: list[str]) -> str:
    """
    Handle the summary command.

    Usage: /meetings summary <date_filter> [--focus <topic>] [--participant <name>]
    """
    date_parts = []
    focus = None
    participant = None

    # Parse arguments
    i = 0
    while i < len(args):
        if args[i] == "--focus" and i + 1 < len(args):
            focus = args[i + 1]
            i += 2
        elif args[i] in ("--participant", "--with") and i + 1 < len(args):
            participant = args[i + 1]
            i += 2
        elif not args[i].startswith("--"):
            date_parts.append(args[i])
            i += 1
        else:
            i += 1

    if not date_parts:
        return "Usage: /meetings summary <date_filter> [--focus <topic>] [--participant <name>]\n\nExamples:\n- /meetings summary today\n- /meetings summary \"this week\" --participant \"Kyle\"\n- /meetings summary \"last month\" --focus \"product decisions\""

    date_filter = " ".join(date_parts)

    try:
        rag = RAGEngine()
        result = rag.summarize_period(date_filter=date_filter, focus=focus, participant=participant)

        # Format response
        lines = [f"## Meeting Summary: {result['period'].title()}", ""]
        lines.append(f"*{result['meetings_included']} meeting(s) included*")
        lines.append("")
        lines.append(result["summary"])

        return "\n".join(lines)

    except Exception as e:
        return f"Failed to generate summary: {e}"


if __name__ == "__main__":
    print(handle_summary(sys.argv[1:]))
