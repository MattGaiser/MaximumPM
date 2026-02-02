from __future__ import annotations

"""Handler for the /meetings ask command."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.query.rag import RAGEngine


def handle_ask(args: list[str]) -> str:
    """
    Handle the ask command.

    Usage: /meetings ask <question> [--date <filter>] [--participant <name>] [--meeting <id>]
    """
    question_parts = []
    date_filter = None
    meeting_id = None
    participant = None

    # Parse arguments
    i = 0
    while i < len(args):
        if args[i] == "--date" and i + 1 < len(args):
            date_filter = args[i + 1]
            i += 2
        elif args[i] == "--meeting" and i + 1 < len(args):
            meeting_id = args[i + 1]
            i += 2
        elif args[i] in ("--participant", "--speaker", "--from") and i + 1 < len(args):
            participant = args[i + 1]
            i += 2
        elif not args[i].startswith("--"):
            question_parts.append(args[i])
            i += 1
        else:
            i += 1

    if not question_parts:
        return "Usage: /meetings ask <question> [--date <filter>] [--participant <name>] [--meeting <id>]\n\nExamples:\n- /meetings ask \"What did we decide about the roadmap?\"\n- /meetings ask \"What did Kyle say?\" --date \"last week\""

    question = " ".join(question_parts)

    try:
        rag = RAGEngine()
        result = rag.ask(
            question=question,
            meeting_id=meeting_id,
            date_filter=date_filter,
            participant=participant,
        )

        # Format response
        lines = [f"## Answer", "", result["answer"], ""]

        if result["sources"]:
            lines.append("### Sources")
            for source in result["sources"]:
                lines.append(f"- {source['meeting_title']} ({source['meeting_date']})")

        lines.append("")
        lines.append(f"*Based on {result['chunks_used']} transcript segments*")

        return "\n".join(lines)

    except Exception as e:
        return f"Failed to answer question: {e}"


if __name__ == "__main__":
    print(handle_ask(sys.argv[1:]))
