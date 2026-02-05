from __future__ import annotations

"""Setup status checker for Claude Meetings."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


@dataclass
class SetupStatus:
    """Status of the Claude Meetings setup."""

    is_complete: bool
    venv_exists: bool
    env_file_exists: bool
    recall_key_set: bool
    openai_key_set: bool
    anthropic_key_set: bool
    recall_key_valid: bool | None = None  # None = not tested
    openai_key_valid: bool | None = None
    anthropic_key_valid: bool | None = None
    missing_items: list[str] = None

    def __post_init__(self):
        if self.missing_items is None:
            self.missing_items = []


def get_project_root() -> Path:
    """Get the project root directory."""
    return Path(__file__).parent.parent.parent


def check_setup_status(validate_keys: bool = False) -> SetupStatus:
    """
    Check if Claude Meetings is properly set up.

    Args:
        validate_keys: If True, also validate API keys against their services

    Returns:
        SetupStatus with details about what's configured
    """
    project_root = get_project_root()
    missing = []

    # Check venv
    venv_exists = (project_root / ".venv").exists()
    if not venv_exists:
        missing.append("Virtual environment (.venv)")

    # Check .env file
    env_file = project_root / ".env"
    env_file_exists = env_file.exists()
    if not env_file_exists:
        missing.append("Configuration file (.env)")

    # Load environment variables from .env if it exists
    recall_key_set = False
    openai_key_set = False
    anthropic_key_set = False

    if env_file_exists:
        # Parse .env file manually to avoid dependency issues
        env_vars = {}
        try:
            with open(env_file) as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, value = line.split("=", 1)
                        env_vars[key.strip()] = value.strip()
        except Exception:
            pass

        recall_key = env_vars.get("RECALL_API_KEY", "")
        openai_key = env_vars.get("OPENAI_API_KEY", "")
        anthropic_key = env_vars.get("ANTHROPIC_API_KEY", "")

        # Check if keys are set (not placeholder values)
        recall_key_set = bool(recall_key) and "your-" not in recall_key.lower()
        openai_key_set = bool(openai_key) and "your-" not in openai_key.lower()
        anthropic_key_set = bool(anthropic_key) and "your-" not in anthropic_key.lower()

        if not recall_key_set:
            missing.append("Recall.ai API key")
        if not openai_key_set:
            missing.append("OpenAI API key")
        if not anthropic_key_set:
            missing.append("Anthropic API key")

    is_complete = (
        venv_exists
        and env_file_exists
        and recall_key_set
        and openai_key_set
        and anthropic_key_set
    )

    return SetupStatus(
        is_complete=is_complete,
        venv_exists=venv_exists,
        env_file_exists=env_file_exists,
        recall_key_set=recall_key_set,
        openai_key_set=openai_key_set,
        anthropic_key_set=anthropic_key_set,
        missing_items=missing,
    )


def get_setup_instructions(status: SetupStatus) -> str:
    """
    Generate setup instructions based on current status.

    Returns Markdown-formatted instructions for Claude Code to present.
    """
    project_root = get_project_root()

    lines = [
        "## Claude Meetings Setup Required",
        "",
        "I notice Claude Meetings isn't fully configured yet. Here's what's needed:",
        "",
    ]

    # Show status
    lines.append("### Current Status")
    lines.append("")
    lines.append(f"- Virtual environment: {'✓' if status.venv_exists else '✗'}")
    lines.append(f"- Configuration file: {'✓' if status.env_file_exists else '✗'}")
    lines.append(f"- Recall.ai API key: {'✓' if status.recall_key_set else '✗'}")
    lines.append(f"- OpenAI API key: {'✓' if status.openai_key_set else '✗'}")
    lines.append(f"- Anthropic API key: {'✓' if status.anthropic_key_set else '✗'}")
    lines.append("")

    # Setup options
    lines.append("### Setup Options")
    lines.append("")
    lines.append("**Option 1: Run the setup wizard** (Recommended)")
    lines.append("")
    lines.append("```bash")
    lines.append(f"cd {project_root}")
    lines.append("python3 setup.py")
    lines.append("```")
    lines.append("")
    lines.append("This will guide you through getting API keys and configuring everything.")
    lines.append("")
    lines.append("**Option 2: Manual setup**")
    lines.append("")

    if not status.venv_exists:
        lines.append("1. Create virtual environment:")
        lines.append("   ```bash")
        lines.append(f"   cd {project_root}")
        lines.append("   python3 -m venv .venv")
        lines.append("   .venv/bin/pip install -e .")
        lines.append("   ```")
        lines.append("")

    if not status.env_file_exists or not all([
        status.recall_key_set, status.openai_key_set, status.anthropic_key_set
    ]):
        lines.append("2. Get your API keys:")
        lines.append("")
        if not status.recall_key_set:
            lines.append("   - **Recall.ai**: https://recall.ai/dashboard/api-keys")
            lines.append("     (For recording meetings and transcripts)")
        if not status.openai_key_set:
            lines.append("   - **OpenAI**: https://platform.openai.com/api-keys")
            lines.append("     (For semantic search embeddings)")
        if not status.anthropic_key_set:
            lines.append("   - **Anthropic**: https://console.anthropic.com/settings/keys")
            lines.append("     (For AI summaries and Q&A)")
        lines.append("")

    lines.append("### Need Help Getting API Keys?")
    lines.append("")
    lines.append("I can help you get each API key. Just tell me which one you need help with:")
    lines.append("- \"Help me get a Recall.ai API key\"")
    lines.append("- \"Help me get an OpenAI API key\"")
    lines.append("- \"Help me get an Anthropic API key\"")
    lines.append("")

    return "\n".join(lines)


def require_setup(func):
    """
    Decorator that checks setup status before running a handler.

    If setup is incomplete, returns setup instructions instead.
    """
    def wrapper(args: list[str]) -> str:
        status = check_setup_status()
        if not status.is_complete:
            return get_setup_instructions(status)
        return func(args)
    return wrapper
