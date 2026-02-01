from __future__ import annotations

"""Command handlers for the meetings skill."""

from .sync_handler import handle_sync
from .search_handler import handle_search
from .ask_handler import handle_ask
from .summary_handler import handle_summary
from .actions_handler import handle_actions
from .list_handler import handle_list
from .participants_handler import handle_participants
from .show_handler import handle_show
from .decisions_handler import handle_decisions
from .stats_handler import handle_stats
from .setup_handler import handle_setup
from .setup_check import check_setup_status, get_setup_instructions
from .autosync_handler import handle_autosync

__all__ = [
    "handle_sync",
    "handle_search",
    "handle_ask",
    "handle_summary",
    "handle_actions",
    "handle_list",
    "handle_participants",
    "handle_show",
    "handle_decisions",
    "handle_stats",
    "handle_setup",
    "handle_autosync",
    "check_setup_status",
    "get_setup_instructions",
]
