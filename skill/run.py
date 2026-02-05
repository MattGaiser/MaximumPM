#!/usr/bin/env python3
"""
Skill runner for Claude Code integration.

This script is called by Claude Code when the /meetings skill is invoked.
It parses the command and delegates to the appropriate handler.
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from skill.handlers import (
    handle_sync,
    handle_search,
    handle_ask,
    handle_summary,
    handle_actions,
    handle_list,
    handle_participants,
    handle_show,
    handle_decisions,
    handle_stats,
    handle_setup,
    handle_autosync,
    check_setup_status,
    get_setup_instructions,
)


HANDLERS = {
    "sync": handle_sync,
    "search": handle_search,
    "ask": handle_ask,
    "summary": handle_summary,
    "actions": handle_actions,
    "list": handle_list,
    "participants": handle_participants,
    "show": handle_show,
    "decisions": handle_decisions,
    "stats": handle_stats,
    "setup": handle_setup,
    "auto-sync": handle_autosync,
}

# Commands that don't require setup to be complete
SETUP_EXEMPT_COMMANDS = {"setup", "auto-sync", "help"}


HELP_TEXT = """
## Claude Meetings - Meeting Management Skill

### Commands

| Command | Description |
|---------|-------------|
| `/meetings setup` | Check setup status or configure API keys |
| `/meetings sync` | Sync new meetings from Recall.ai |
| `/meetings search <query>` | Search meeting transcripts |
| `/meetings ask <question>` | Ask a question about your meetings |
| `/meetings summary <period>` | Generate a summary for a time period |
| `/meetings actions` | List action items from meetings |
| `/meetings list` | List recent meetings |
| `/meetings participants` | List all meeting participants |
| `/meetings show <id>` | Show details for a specific meeting |
| `/meetings decisions` | Find decisions made in meetings |
| `/meetings stats` | Show meeting statistics |
| `/meetings auto-sync` | Set up automatic meeting syncing |

### First Time Setup

If this is your first time, run:
```
/meetings setup
```

This will guide you through configuring your API keys.

### Examples

```
/meetings sync
/meetings search "pricing discussion" --date "this week"
/meetings ask "What did we decide about the Q2 roadmap?"
/meetings summary "last week" --focus "product decisions"
/meetings actions --assigned "John"
/meetings list --date "this month" --platform zoom
/meetings list --participant "Sarah" --date "last week"
/meetings participants
/meetings decisions --topic "budget" --date "January"
```

### Date Filters

Supported date filters:
- `today`, `yesterday`
- `this week`, `last week`
- `this month`, `last month`
- `last N days` (e.g., "last 7 days")
- `YYYY-MM-DD` (specific date)
- Month names (e.g., "January", "Feb")
"""


def main():
    """Main entry point for the skill."""
    args = sys.argv[1:]

    if not args or args[0] in ("--help", "-h", "help"):
        print(HELP_TEXT)
        return

    command = args[0].lower()
    command_args = args[1:]

    if command not in HANDLERS:
        print(f"Unknown command: {command}")
        print(f"\nAvailable commands: {', '.join(HANDLERS.keys())}")
        print("\nRun `/meetings help` for full documentation.")
        return

    # Check if setup is required for this command
    if command not in SETUP_EXEMPT_COMMANDS:
        status = check_setup_status()
        if not status.is_complete:
            print(get_setup_instructions(status))
            return

    handler = HANDLERS[command]
    result = handler(command_args)
    print(result)


if __name__ == "__main__":
    main()
