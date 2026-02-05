"""Centralized logging configuration for Claude Meetings."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Literal

from .config import config

# Log format
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# Log file path
LOG_FILE = Path(config.data_dir) / "claude-meetings.log"

# Module-level logger cache
_loggers: dict[str, logging.Logger] = {}
_initialized = False


def setup_logging(
    level: int = logging.INFO,
    log_to_file: bool = True,
    log_to_console: bool = True,
) -> None:
    """
    Set up the root logger for Claude Meetings.

    Args:
        level: Logging level (default: INFO)
        log_to_file: Whether to log to file
        log_to_console: Whether to log to console (respects quiet mode)
    """
    global _initialized

    if _initialized:
        return

    # Ensure log directory exists
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    # Get root logger for our package
    root_logger = logging.getLogger("claude_meetings")
    root_logger.setLevel(level)

    # Remove existing handlers
    root_logger.handlers.clear()

    formatter = logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)

    # File handler - always logs INFO and above
    if log_to_file:
        file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)

    # Console handler - respects TTY
    if log_to_console and sys.stderr.isatty():
        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)

    _initialized = True


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger for a specific module.

    Args:
        name: Logger name (typically __name__)

    Returns:
        Configured logger instance

    Example:
        from src.logging_config import get_logger
        logger = get_logger(__name__)
        logger.info("Processing meeting...")
    """
    # Ensure logging is set up
    if not _initialized:
        setup_logging()

    # Normalize name to be under our package
    if not name.startswith("claude_meetings"):
        # Convert src.module to claude_meetings.module
        if name.startswith("src."):
            name = "claude_meetings." + name[4:]
        else:
            name = "claude_meetings." + name

    if name not in _loggers:
        _loggers[name] = logging.getLogger(name)

    return _loggers[name]


class LogContext:
    """Context manager for temporary log level changes."""

    def __init__(self, logger: logging.Logger, level: int):
        self.logger = logger
        self.new_level = level
        self.old_level = logger.level

    def __enter__(self):
        self.logger.setLevel(self.new_level)
        return self.logger

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.logger.setLevel(self.old_level)
        return False


def silence_logger(name: str) -> None:
    """Silence a specific logger (set to WARNING only)."""
    logging.getLogger(name).setLevel(logging.WARNING)


def set_debug_mode() -> None:
    """Enable debug mode for all Claude Meetings loggers."""
    root = logging.getLogger("claude_meetings")
    root.setLevel(logging.DEBUG)
    for handler in root.handlers:
        handler.setLevel(logging.DEBUG)
