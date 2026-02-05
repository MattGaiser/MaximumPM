"""
Background sync daemon for Claude Meetings.

Provides OS-agnostic scheduled syncing that works on Linux, macOS, Windows, and WSL.
"""

from __future__ import annotations

import atexit
import logging
import os
import signal
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from .config import config

# Daemon state files
PID_FILE = Path(config.data_dir) / "daemon.pid"
LOG_FILE = Path(config.data_dir) / "daemon.log"
STATUS_FILE = Path(config.data_dir) / "daemon.status"


def setup_logging() -> logging.Logger:
    """Set up logging for the daemon."""
    logger = logging.getLogger("claude_meetings.daemon")
    logger.setLevel(logging.INFO)

    # File handler
    file_handler = logging.FileHandler(LOG_FILE)
    file_handler.setLevel(logging.INFO)
    file_formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    # Also log to stdout if not daemonized
    if sys.stdout.isatty():
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(file_formatter)
        logger.addHandler(console_handler)

    return logger


def write_pid_file():
    """Write current process ID to PID file."""
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()))


def remove_pid_file():
    """Remove PID file on exit."""
    if PID_FILE.exists():
        PID_FILE.unlink()


def write_status(status: str, last_sync: datetime | None = None, next_sync: datetime | None = None):
    """Write daemon status to file."""
    lines = [f"status: {status}"]
    if last_sync:
        lines.append(f"last_sync: {last_sync.isoformat()}")
    if next_sync:
        lines.append(f"next_sync: {next_sync.isoformat()}")
    lines.append(f"updated: {datetime.now().isoformat()}")
    STATUS_FILE.write_text("\n".join(lines))


def read_status() -> dict:
    """Read daemon status from file."""
    if not STATUS_FILE.exists():
        return {"status": "not_running"}

    status = {}
    try:
        for line in STATUS_FILE.read_text().strip().split("\n"):
            if ": " in line:
                key, value = line.split(": ", 1)
                status[key] = value
    except Exception:
        return {"status": "unknown"}

    return status


def is_daemon_running() -> tuple[bool, int | None]:
    """Check if daemon is currently running."""
    if not PID_FILE.exists():
        return False, None

    try:
        pid = int(PID_FILE.read_text().strip())

        # Check if process exists
        # os.kill with signal 0 doesn't kill, just checks if process exists
        os.kill(pid, 0)
        return True, pid
    except (ValueError, ProcessLookupError, PermissionError):
        # PID file exists but process doesn't - stale PID file
        remove_pid_file()
        return False, None


def stop_daemon() -> tuple[bool, str]:
    """Stop the running daemon."""
    running, pid = is_daemon_running()

    if not running:
        return False, "Daemon is not running"

    try:
        # Send SIGTERM for graceful shutdown
        os.kill(pid, signal.SIGTERM)

        # Wait for process to stop (up to 5 seconds)
        for _ in range(50):
            time.sleep(0.1)
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                # Process has stopped
                remove_pid_file()
                write_status("stopped")
                return True, f"Daemon stopped (PID {pid})"

        # Force kill if still running
        os.kill(pid, signal.SIGKILL)
        remove_pid_file()
        write_status("stopped")
        return True, f"Daemon force killed (PID {pid})"

    except PermissionError:
        return False, f"Permission denied to stop daemon (PID {pid})"
    except Exception as e:
        return False, f"Error stopping daemon: {e}"


def do_sync(logger: logging.Logger) -> bool:
    """Perform a sync operation."""
    try:
        from .pipeline.sync import SyncPipeline

        logger.info("Starting sync...")
        pipeline = SyncPipeline()
        stats = pipeline.sync(enrich=True, verbose=False)

        logger.info(
            f"Sync complete: {stats['synced']} synced, "
            f"{stats['skipped']} skipped, {stats['errors']} errors"
        )
        return True

    except Exception as e:
        logger.error(f"Sync failed: {e}")
        return False


def calculate_next_sync_time(sync_minute: int = 5) -> datetime:
    """
    Calculate the next sync time aligned to clock.

    Args:
        sync_minute: Minute of each hour to sync (default: 5, i.e., :05 past)

    Returns:
        Next datetime to sync
    """
    now = datetime.now()

    # Create a time for this hour at the sync minute
    next_sync = now.replace(minute=sync_minute, second=0, microsecond=0)

    # If we've already passed that time this hour, move to next hour
    if now >= next_sync:
        # Add one hour using timedelta to handle day rollover correctly
        next_sync = next_sync + timedelta(hours=1)

    return next_sync


def run_daemon(interval_minutes: int = 60, run_once: bool = False, sync_minute: int = 5):
    """
    Run the sync daemon.

    Args:
        interval_minutes: Minutes between sync operations (default: 60 = hourly)
        run_once: If True, sync once and exit (useful for testing)
        sync_minute: Minute of each hour to sync at (default: 5 = :05 past)
    """
    # Check if already running
    running, pid = is_daemon_running()
    if running:
        print(f"Daemon is already running (PID {pid})")
        sys.exit(1)

    logger = setup_logging()

    if interval_minutes == 60:
        logger.info(f"Starting Claude Meetings sync daemon (hourly at :{sync_minute:02d})")
    else:
        logger.info(f"Starting Claude Meetings sync daemon (every {interval_minutes} minutes)")

    # Write PID file
    write_pid_file()
    atexit.register(remove_pid_file)

    # Handle shutdown signals
    shutdown_requested = False

    def handle_shutdown(signum, frame):
        nonlocal shutdown_requested
        logger.info("Shutdown signal received")
        shutdown_requested = True

    signal.signal(signal.SIGTERM, handle_shutdown)
    signal.signal(signal.SIGINT, handle_shutdown)

    # Initial sync
    write_status("running", last_sync=None, next_sync=datetime.now())
    do_sync(logger)
    last_sync = datetime.now()

    if run_once:
        logger.info("Run-once mode, exiting")
        write_status("stopped", last_sync=last_sync)
        return

    # Main loop - use clock-aligned scheduling for hourly syncs
    while not shutdown_requested:
        if interval_minutes == 60:
            # Clock-aligned: sync at :05 (or configured minute) past each hour
            next_sync = calculate_next_sync_time(sync_minute)
        else:
            # Interval-based: sync every N minutes from now
            next_sync = datetime.now() + timedelta(minutes=interval_minutes)
            next_sync = next_sync.replace(second=0, microsecond=0)

        write_status("running", last_sync=last_sync, next_sync=next_sync)

        logger.info(f"Next sync at {next_sync.strftime('%H:%M')}")

        # Sleep until next sync time, checking for shutdown every second
        while datetime.now() < next_sync and not shutdown_requested:
            time.sleep(1)

        if not shutdown_requested:
            do_sync(logger)
            last_sync = datetime.now()

    logger.info("Daemon stopped")
    write_status("stopped", last_sync=last_sync)


def start_daemon_background(interval_minutes: int = 60) -> tuple[bool, str]:
    """
    Start the daemon as a background process.

    Returns:
        Tuple of (success, message)
    """
    running, pid = is_daemon_running()
    if running:
        return False, f"Daemon is already running (PID {pid})"

    import subprocess

    python_exe = sys.executable
    daemon_script = Path(__file__).parent.parent / "meetings.py"
    project_root = Path(__file__).parent.parent

    # Ensure data directory exists for log file
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    # Start as background process using 'run' action (which handles its own logging)
    try:
        if sys.platform == "win32":
            # Windows: use CREATE_NEW_PROCESS_GROUP and DETACHED_PROCESS
            DETACHED_PROCESS = 0x00000008
            CREATE_NEW_PROCESS_GROUP = 0x00000200

            # Open log file for output
            log_file = open(LOG_FILE.parent / "daemon_startup.log", "w")

            process = subprocess.Popen(
                [python_exe, str(daemon_script), "daemon", "run", "--interval", str(interval_minutes)],
                creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
                stdout=log_file,
                stderr=log_file,
                stdin=subprocess.DEVNULL,
                cwd=str(project_root),
            )
        else:
            # Unix: use nohup-style approach with proper file handles
            # Open files for stdout/stderr
            log_file = open(LOG_FILE.parent / "daemon_startup.log", "w")

            process = subprocess.Popen(
                [python_exe, str(daemon_script), "daemon", "run", "--interval", str(interval_minutes)],
                start_new_session=True,
                stdout=log_file,
                stderr=log_file,
                stdin=subprocess.DEVNULL,
                cwd=str(project_root),
            )

        # Wait briefly to see if it started successfully
        time.sleep(1.0)

        if process.poll() is not None:
            # Process exited - read the log for errors
            try:
                startup_log = (LOG_FILE.parent / "daemon_startup.log").read_text()
                return False, f"Daemon failed to start: {startup_log[:200]}"
            except:
                return False, "Daemon failed to start"

        # Verify by checking if PID file was created
        time.sleep(0.5)
        if PID_FILE.exists():
            actual_pid = int(PID_FILE.read_text().strip())
            return True, f"Daemon started (PID {actual_pid}), syncing every {interval_minutes} minutes"

        return True, f"Daemon started (PID {process.pid}), syncing every {interval_minutes} minutes"

    except Exception as e:
        return False, f"Failed to start daemon: {e}"


def get_daemon_status() -> dict:
    """Get comprehensive daemon status."""
    running, pid = is_daemon_running()
    status = read_status()

    return {
        "running": running,
        "pid": pid,
        "status": status.get("status", "unknown"),
        "last_sync": status.get("last_sync"),
        "next_sync": status.get("next_sync"),
        "log_file": str(LOG_FILE),
    }
