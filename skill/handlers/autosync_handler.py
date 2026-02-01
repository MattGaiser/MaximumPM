from __future__ import annotations

"""Handler for the /meetings auto-sync command (daemon-based)."""

import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


def handle_autosync(args: list[str]) -> str:
    """
    Handle the auto-sync command using the background daemon.

    Usage:
        /meetings auto-sync           - Show status
        /meetings auto-sync start     - Start daemon
        /meetings auto-sync stop      - Stop daemon
        /meetings auto-sync --interval 15  - Start with custom interval
    """
    from src.daemon import (
        start_daemon_background,
        stop_daemon,
        get_daemon_status,
    )

    # Parse arguments
    action = "status"
    interval = 60  # Default: hourly, syncing at :05 past each hour

    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("start", "stop", "status"):
            action = arg
        elif arg == "--interval" and i + 1 < len(args):
            try:
                interval = int(args[i + 1])
                i += 1
            except ValueError:
                return f"Invalid interval: {args[i + 1]}"
        elif arg == "--status":
            action = "status"
        elif arg == "--stop":
            action = "stop"
        i += 1

    if action == "status":
        return format_daemon_status()

    elif action == "start":
        success, message = start_daemon_background(interval_minutes=interval)
        if success:
            lines = [
                "## Auto-Sync Started",
                "",
                f"✓ {message}",
                "",
                "The daemon will sync meetings in the background.",
                "",
                "**Commands:**",
                "- `/meetings auto-sync` - Check status",
                "- `/meetings auto-sync stop` - Stop daemon",
            ]
            return "\n".join(lines)
        else:
            return f"✗ Failed to start: {message}"

    elif action == "stop":
        success, message = stop_daemon()
        if success:
            return f"✓ {message}"
        else:
            return f"⚠️ {message}"

    return format_daemon_status()


def format_daemon_status() -> str:
    """Format daemon status for display."""
    from src.daemon import get_daemon_status

    status = get_daemon_status()

    lines = ["## Auto-Sync Status", ""]

    if status["running"]:
        lines.append(f"**Status:** 🟢 Running (PID {status['pid']})")
        lines.append("")

        if status.get("last_sync"):
            lines.append(f"**Last sync:** {status['last_sync']}")
        if status.get("next_sync"):
            lines.append(f"**Next sync:** {status['next_sync']}")

        lines.append("")
        lines.append("**Commands:**")
        lines.append("- `/meetings auto-sync stop` - Stop the daemon")

    else:
        lines.append("**Status:** ⚪ Not running")
        lines.append("")
        lines.append("Auto-sync is not active. Meetings are only synced when you run `/meetings sync`.")
        lines.append("")
        lines.append("**Start auto-sync:**")
        lines.append("```")
        lines.append("/meetings auto-sync start")
        lines.append("```")
        lines.append("")
        lines.append("**Options:**")
        lines.append("- `/meetings auto-sync start` - Sync hourly at :05 past (default)")
        lines.append("- `/meetings auto-sync start --interval 30` - Sync every 30 minutes")

    lines.append("")
    lines.append(f"**Log file:** `{status['log_file']}`")

    return "\n".join(lines)


if __name__ == "__main__":
    print(handle_autosync(sys.argv[1:]))
