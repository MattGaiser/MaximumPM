from __future__ import annotations

"""Handler for the /meetings search command."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.query.search import MeetingSearch


def handle_search(args: list[str]) -> str:
    """
    Handle the search command.

    Usage: /meetings search <query> [--date <filter>] [--participant <name>] [--limit N]
    """
    query_parts = []
    date_filter = None
    participant = None
    limit = 10

    # Parse arguments
    i = 0
    while i < len(args):
        if args[i] == "--date" and i + 1 < len(args):
            date_filter = args[i + 1]
            i += 2
        elif args[i] in ("--participant", "--speaker", "--from") and i + 1 < len(args):
            participant = args[i + 1]
            i += 2
        elif args[i] == "--limit" and i + 1 < len(args):
            try:
                limit = int(args[i + 1])
            except ValueError:
                pass
            i += 2
        elif not args[i].startswith("--"):
            query_parts.append(args[i])
            i += 1
        else:
            i += 1

    if not query_parts:
        return "Usage: /meetings search <query> [--date <filter>] [--participant <name>] [--limit N]\n\nExamples:\n- /meetings search pricing --date \"this week\"\n- /meetings search roadmap --participant \"Kyle\""

    query = " ".join(query_parts)

    try:
        search = MeetingSearch()

        # Build search with filters
        if date_filter or participant:
            date_range = search._parse_date_filter(date_filter) if date_filter else (None, None)
            results = search.search_transcripts(
                query=query,
                limit=limit,
                date_range=date_range,
                speaker=participant,
            )
        else:
            results = search.search_transcripts(query, limit=limit)

        if not results:
            return f"No results found for: {query}"

        # Format results
        lines = [f"## Search Results for \"{query}\"", ""]

        for i, result in enumerate(results, 1):
            chunk = result.chunk
            # Truncate text for display
            text_preview = chunk.text[:300] + "..." if len(chunk.text) > 300 else chunk.text

            lines.append(f"### {i}. {chunk.meeting_title}")
            lines.append(f"*{chunk.meeting_date} | Score: {result.score:.3f}*")
            lines.append("")
            lines.append(f"> {text_preview}")
            lines.append("")

        return "\n".join(lines)

    except Exception as e:
        return f"Search failed: {e}"


if __name__ == "__main__":
    print(handle_search(sys.argv[1:]))
