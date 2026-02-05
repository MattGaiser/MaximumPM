#!/usr/bin/env python3
"""
Interactive setup wizard for Claude Meetings.

Run with: python3 setup.py

This script will:
1. Check system prerequisites
2. Check Python version
3. Create a virtual environment
4. Install dependencies
5. Prompt for API keys and validate them
6. Create the .env configuration file
7. Optionally set up automatic syncing
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

# Minimum Python version
MIN_PYTHON = (3, 10)

# Project root directory
PROJECT_ROOT = Path(__file__).parent.absolute()
VENV_DIR = PROJECT_ROOT / ".venv"
ENV_FILE = PROJECT_ROOT / ".env"
GITIGNORE = PROJECT_ROOT / ".gitignore"


def print_banner():
    """Print welcome banner."""
    print("\n" + "=" * 60)
    print("  Claude Meetings Setup Wizard")
    print("  Your AI-powered meeting memory")
    print("=" * 60 + "\n")


def print_step(step: int, total: int, message: str):
    """Print a step header."""
    print(f"\n[{step}/{total}] {message}")
    print("-" * 40)


def print_success(message: str):
    """Print success message."""
    print(f"  ✓ {message}")


def print_error(message: str):
    """Print error message."""
    print(f"  ✗ {message}")


def print_info(message: str):
    """Print info message."""
    print(f"  → {message}")


def check_prerequisites() -> bool:
    """
    Check system prerequisites before setup.

    Returns True if all prerequisites are met, False otherwise.
    Prints detailed instructions for missing prerequisites.
    """
    issues = []
    install_commands = []

    # Detect OS/environment
    is_wsl = "microsoft" in os.uname().release.lower() if hasattr(os, 'uname') else False
    is_macos = sys.platform == "darwin"
    is_linux = sys.platform.startswith("linux")
    is_windows = sys.platform == "win32"

    print_info(f"Detected platform: {get_platform_name()}")

    # Check Python version
    current = sys.version_info[:2]
    if current < MIN_PYTHON:
        issues.append(f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+ required (you have {current[0]}.{current[1]})")
        if is_linux or is_wsl:
            install_commands.append("sudo apt update && sudo apt install python3")
        elif is_macos:
            install_commands.append("brew install python3")
    else:
        print_success(f"Python {current[0]}.{current[1]} detected")

    # Check for venv module
    try:
        import venv
        print_success("venv module available")
    except ImportError:
        issues.append("Python venv module not installed")
        if is_linux or is_wsl:
            install_commands.append("sudo apt install python3-venv")
        elif is_macos:
            install_commands.append("# venv should be included with Python from brew")

    # Check for pip
    try:
        import pip
        print_success("pip available")
    except ImportError:
        # Try running pip as module
        result = subprocess.run(
            [sys.executable, "-m", "pip", "--version"],
            capture_output=True
        )
        if result.returncode != 0:
            issues.append("pip not installed")
            if is_linux or is_wsl:
                install_commands.append("sudo apt install python3-pip")
            elif is_macos:
                install_commands.append("python3 -m ensurepip")
        else:
            print_success("pip available")

    # Check for git (optional but recommended)
    if shutil.which("git"):
        print_success("git available")
    else:
        print_info("git not found (optional - needed only for updates)")
        if is_linux or is_wsl:
            install_commands.append("sudo apt install git  # optional")
        elif is_macos:
            install_commands.append("brew install git  # optional")

    # If there are issues, print install instructions
    if issues:
        print()
        print_error("Missing prerequisites:")
        for issue in issues:
            print(f"    • {issue}")
        print()
        print("  To fix, run these commands:")
        print()
        for cmd in install_commands:
            print(f"    {cmd}")
        print()
        return False

    return True


def get_platform_name() -> str:
    """Get a human-readable platform name."""
    if sys.platform == "win32":
        return "Windows"
    elif sys.platform == "darwin":
        return "macOS"
    elif sys.platform.startswith("linux"):
        # Check for WSL
        try:
            with open("/proc/version", "r") as f:
                if "microsoft" in f.read().lower():
                    return "WSL (Windows Subsystem for Linux)"
        except:
            pass
        return "Linux"
    return sys.platform


def check_python_version() -> bool:
    """Check if Python version is sufficient."""
    current = sys.version_info[:2]
    if current < MIN_PYTHON:
        print_error(f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+ required, you have {current[0]}.{current[1]}")
        return False
    print_success(f"Python {current[0]}.{current[1]} detected")
    return True


def create_venv() -> bool:
    """Create virtual environment if it doesn't exist."""
    if VENV_DIR.exists():
        print_success("Virtual environment already exists")
        return True

    print_info("Creating virtual environment...")
    try:
        subprocess.run(
            [sys.executable, "-m", "venv", str(VENV_DIR)],
            check=True,
            capture_output=True
        )
        print_success("Virtual environment created")
        return True
    except subprocess.CalledProcessError as e:
        print_error(f"Failed to create venv: {e}")
        return False


def get_venv_python() -> Path:
    """Get path to venv Python executable."""
    if sys.platform == "win32":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def get_venv_pip() -> Path:
    """Get path to venv pip executable."""
    if sys.platform == "win32":
        return VENV_DIR / "Scripts" / "pip.exe"
    return VENV_DIR / "bin" / "pip"


def install_dependencies() -> bool:
    """Install project dependencies."""
    pip_path = get_venv_pip()

    print_info("Installing dependencies (this may take a minute)...")
    try:
        # Upgrade pip first
        subprocess.run(
            [str(pip_path), "install", "--upgrade", "pip"],
            check=True,
            capture_output=True
        )

        # Install project in editable mode
        subprocess.run(
            [str(pip_path), "install", "-e", str(PROJECT_ROOT)],
            check=True,
            capture_output=True
        )
        print_success("Dependencies installed")
        return True
    except subprocess.CalledProcessError as e:
        print_error(f"Failed to install dependencies: {e}")
        print_info("Try running manually: .venv/bin/pip install -e .")
        return False


def prompt_for_key(name: str, env_var: str, signup_url: str, description: str) -> str | None:
    """Prompt user for an API key."""
    print(f"\n  {name}")
    print(f"  {description}")
    print(f"  Get your key at: {signup_url}")
    print()

    while True:
        key = input(f"  Paste your {name} (or 'skip' to skip): ").strip()

        if key.lower() == 'skip':
            print_info(f"Skipping {name} - you'll need to add it later")
            return None

        if not key:
            print_error("Key cannot be empty")
            continue

        # Basic format validation
        if env_var == "RECALL_API_KEY" and len(key) < 20:
            print_error("That doesn't look like a valid Recall API key")
            continue

        if env_var == "OPENAI_API_KEY" and not key.startswith("sk-"):
            print_error("OpenAI keys should start with 'sk-'")
            continue

        if env_var == "ANTHROPIC_API_KEY" and not key.startswith("sk-ant-"):
            print_error("Anthropic keys should start with 'sk-ant-'")
            continue

        return key


def validate_recall_key(key: str) -> bool:
    """Validate Recall.ai API key by making a test request."""
    print_info("Validating Recall API key...")
    try:
        import urllib.request
        import urllib.error

        req = urllib.request.Request(
            "https://us-west-2.recall.ai/api/v1/bot?limit=1",
            headers={"Authorization": f"Token {key}"}
        )
        urllib.request.urlopen(req, timeout=10)
        print_success("Recall API key is valid")
        return True
    except urllib.error.HTTPError as e:
        if e.code == 401:
            print_error("Invalid Recall API key (unauthorized)")
        else:
            print_error(f"Recall API error: {e.code}")
        return False
    except Exception as e:
        print_error(f"Could not validate Recall key: {e}")
        print_info("Continuing anyway - you can test later")
        return True  # Don't block setup for network issues


def validate_openai_key(key: str) -> bool:
    """Validate OpenAI API key by making a test request."""
    print_info("Validating OpenAI API key...")
    try:
        import urllib.request
        import urllib.error
        import json

        req = urllib.request.Request(
            "https://api.openai.com/v1/models",
            headers={"Authorization": f"Bearer {key}"}
        )
        urllib.request.urlopen(req, timeout=10)
        print_success("OpenAI API key is valid")
        return True
    except urllib.error.HTTPError as e:
        if e.code == 401:
            print_error("Invalid OpenAI API key (unauthorized)")
        else:
            print_error(f"OpenAI API error: {e.code}")
        return False
    except Exception as e:
        print_error(f"Could not validate OpenAI key: {e}")
        print_info("Continuing anyway - you can test later")
        return True


def validate_anthropic_key(key: str) -> bool:
    """Validate Anthropic API key by making a test request."""
    print_info("Validating Anthropic API key...")
    try:
        import urllib.request
        import urllib.error

        # Just check if the key format is accepted - Anthropic doesn't have a simple validation endpoint
        # We'll do a minimal request
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json"
            },
            data=b'{"model":"claude-3-haiku-20240307","max_tokens":1,"messages":[{"role":"user","content":"hi"}]}'
        )
        urllib.request.urlopen(req, timeout=10)
        print_success("Anthropic API key is valid")
        return True
    except urllib.error.HTTPError as e:
        if e.code == 401:
            print_error("Invalid Anthropic API key (unauthorized)")
            return False
        elif e.code == 400:
            # Bad request but auth worked
            print_success("Anthropic API key is valid")
            return True
        else:
            print_info(f"Anthropic returned {e.code} - key format looks ok")
            return True
    except Exception as e:
        print_error(f"Could not validate Anthropic key: {e}")
        print_info("Continuing anyway - you can test later")
        return True


def write_env_file(keys: dict) -> bool:
    """Write the .env configuration file."""
    content = """# Claude Meetings Configuration
# Generated by setup.py - DO NOT COMMIT THIS FILE

# Recall.ai Configuration
RECALL_API_KEY={recall_key}
RECALL_REGION=us-west-2

# OpenAI Configuration (for embeddings)
OPENAI_API_KEY={openai_key}

# Anthropic Configuration (for summaries and enrichment)
ANTHROPIC_API_KEY={anthropic_key}

# Data paths (optional, defaults shown)
DATA_DIR=./data
SQLITE_DB_PATH=./data/meetings.db
VECTOR_DB_PATH=./data/vectors
TRANSCRIPTS_PATH=./data/transcripts
""".format(
        recall_key=keys.get("RECALL_API_KEY", "your-recall-api-key-here"),
        openai_key=keys.get("OPENAI_API_KEY", "your-openai-api-key-here"),
        anthropic_key=keys.get("ANTHROPIC_API_KEY", "your-anthropic-api-key-here"),
    )

    try:
        ENV_FILE.write_text(content)
        print_success(f"Configuration saved to {ENV_FILE}")
        return True
    except Exception as e:
        print_error(f"Failed to write .env file: {e}")
        return False


def ensure_gitignore():
    """Ensure .env is in .gitignore."""
    if not GITIGNORE.exists():
        GITIGNORE.write_text(".env\n")
        print_success("Created .gitignore with .env")
        return

    content = GITIGNORE.read_text()
    if ".env" not in content:
        with open(GITIGNORE, "a") as f:
            f.write("\n.env\n")
        print_success("Added .env to .gitignore")
    else:
        print_success(".env already in .gitignore")


def create_data_dirs():
    """Create data directories."""
    dirs = [
        PROJECT_ROOT / "data",
        PROJECT_ROOT / "data" / "transcripts",
        PROJECT_ROOT / "data" / "vectors",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    print_success("Data directories created")


def print_next_steps(venv_python: Path):
    """Print next steps for the user."""
    print("\n" + "=" * 60)
    print("  Setup Complete!")
    print("=" * 60)

    print("\n  Next steps:\n")
    print("  1. Set up Recall.ai calendar integration:")
    print("     https://recall.ai/dashboard/calendar")
    print()
    print("  2. Test the installation:")
    print(f"     {venv_python} meetings.py check")
    print()
    print("  3. Sync your first meetings:")
    print(f"     {venv_python} meetings.py sync")
    print()
    print("  4. Ask questions about your meetings:")
    print(f"     {venv_python} meetings.py ask \"What was discussed today?\"")
    print()
    print("  If using Claude Code, you can also use the /meetings skill!")
    print()


def setup_auto_sync() -> bool:
    """
    Set up automatic syncing of meetings.

    Offers OS-appropriate options for scheduling.
    """
    print("\n  Would you like to set up automatic meeting sync?")
    print("  This will periodically pull new meetings from Recall.ai")
    print()
    response = input("  Set up auto-sync? (y/N): ").strip().lower()

    if response != 'y':
        print_info("Skipping auto-sync setup")
        return True

    platform = get_platform_name()
    venv_python = get_venv_python()
    sync_script = PROJECT_ROOT / "meetings.py"

    if "WSL" in platform or "Linux" in platform or platform == "macOS":
        return setup_cron_job(venv_python, sync_script)
    else:
        print_info("For Windows (native), use Task Scheduler to run:")
        print(f"    {venv_python} {sync_script} sync")
        print("  every 30 minutes.")
        return True


def setup_cron_job(venv_python: Path, sync_script: Path) -> bool:
    """Set up a cron job for automatic syncing."""
    print()
    print("  Cron options:")
    print("    1. Every 30 minutes (recommended)")
    print("    2. Every hour")
    print("    3. Skip - I'll sync manually")
    print()

    choice = input("  Choose option (1/2/3): ").strip()

    if choice == "3":
        print_info("Skipping cron setup")
        return True

    if choice == "1":
        schedule = "*/30 * * * *"
        schedule_desc = "every 30 minutes"
    elif choice == "2":
        schedule = "0 * * * *"
        schedule_desc = "every hour"
    else:
        print_error("Invalid choice, skipping cron setup")
        return True

    cron_line = f'{schedule} cd {PROJECT_ROOT} && {venv_python} {sync_script} sync >> {PROJECT_ROOT}/data/sync.log 2>&1'

    print()
    print(f"  This will sync {schedule_desc}.")
    print()
    print("  Cron entry to add:")
    print(f"    {cron_line}")
    print()

    add_auto = input("  Add to crontab automatically? (y/N): ").strip().lower()

    if add_auto == 'y':
        try:
            # Get existing crontab
            result = subprocess.run(
                ["crontab", "-l"],
                capture_output=True,
                text=True
            )
            existing = result.stdout if result.returncode == 0 else ""

            # Check if already added
            if "Claude Meetings" in existing or "meetings.py sync" in existing:
                print_info("Cron job already exists")
                return True

            # Add comment and new line
            new_crontab = existing.rstrip() + f"\n# Claude Meetings auto-sync\n{cron_line}\n"

            # Write new crontab
            process = subprocess.Popen(
                ["crontab", "-"],
                stdin=subprocess.PIPE,
                text=True
            )
            process.communicate(new_crontab)

            if process.returncode == 0:
                print_success(f"Cron job added - syncing {schedule_desc}")

                # Check if cron is running (especially for WSL)
                check_cron_service()
                return True
            else:
                print_error("Failed to add cron job")
                return False

        except FileNotFoundError:
            print_error("crontab command not found")
            print_info("Install cron with: sudo apt install cron")
            return False
        except Exception as e:
            print_error(f"Failed to set up cron: {e}")
            return False
    else:
        print()
        print("  To add manually, run:")
        print("    crontab -e")
        print("  Then add this line:")
        print(f"    {cron_line}")
        return True


def check_cron_service():
    """Check if cron service is running, especially important for WSL."""
    platform = get_platform_name()

    if "WSL" not in platform:
        return

    # Check if cron is running
    result = subprocess.run(
        ["service", "cron", "status"],
        capture_output=True,
        text=True
    )

    if "is running" not in result.stdout.lower() and result.returncode != 0:
        print()
        print_info("Note: In WSL, cron may not start automatically.")
        print("  To start cron, run:")
        print("    sudo service cron start")
        print()
        print("  To start cron automatically when WSL opens, add to ~/.bashrc:")
        print("    [ -z \"$(service cron status 2>/dev/null | grep running)\" ] && sudo service cron start > /dev/null 2>&1")


def main():
    """Run the setup wizard."""
    print_banner()

    total_steps = 6

    # Step 1: Check prerequisites
    print_step(1, total_steps, "Checking prerequisites")
    if not check_prerequisites():
        print()
        print("  Please install the missing prerequisites and run setup again.")
        sys.exit(1)

    # Step 2: Create venv
    print_step(2, total_steps, "Setting up virtual environment")
    if not create_venv():
        sys.exit(1)

    # Step 3: Install dependencies
    print_step(3, total_steps, "Installing dependencies")
    if not install_dependencies():
        sys.exit(1)

    # Step 4: Collect and validate API keys
    print_step(4, total_steps, "Configuring API keys")

    keys = {}

    # Check for existing .env
    if ENV_FILE.exists():
        print_info("Existing .env file found")
        response = input("  Overwrite existing configuration? (y/N): ").strip().lower()
        if response != 'y':
            print_info("Keeping existing configuration")
            print_next_steps(get_venv_python())
            return

    # Recall.ai
    recall_key = prompt_for_key(
        "Recall.ai API Key",
        "RECALL_API_KEY",
        "https://recall.ai/dashboard/api-keys",
        "Required for recording meetings and getting transcripts"
    )
    if recall_key:
        if validate_recall_key(recall_key):
            keys["RECALL_API_KEY"] = recall_key
        else:
            retry = input("  Use this key anyway? (y/N): ").strip().lower()
            if retry == 'y':
                keys["RECALL_API_KEY"] = recall_key

    # OpenAI
    openai_key = prompt_for_key(
        "OpenAI API Key",
        "OPENAI_API_KEY",
        "https://platform.openai.com/api-keys",
        "Required for generating embeddings (semantic search)"
    )
    if openai_key:
        if validate_openai_key(openai_key):
            keys["OPENAI_API_KEY"] = openai_key
        else:
            retry = input("  Use this key anyway? (y/N): ").strip().lower()
            if retry == 'y':
                keys["OPENAI_API_KEY"] = openai_key

    # Anthropic
    anthropic_key = prompt_for_key(
        "Anthropic API Key",
        "ANTHROPIC_API_KEY",
        "https://console.anthropic.com/settings/keys",
        "Required for AI summaries and Q&A"
    )
    if anthropic_key:
        if validate_anthropic_key(anthropic_key):
            keys["ANTHROPIC_API_KEY"] = anthropic_key
        else:
            retry = input("  Use this key anyway? (y/N): ").strip().lower()
            if retry == 'y':
                keys["ANTHROPIC_API_KEY"] = anthropic_key

    # Step 5: Write configuration
    print_step(5, total_steps, "Saving configuration")

    if not write_env_file(keys):
        sys.exit(1)

    ensure_gitignore()
    create_data_dirs()

    # Step 6: Set up auto-sync (optional)
    print_step(6, total_steps, "Automatic sync (optional)")
    setup_auto_sync()

    # Done!
    print_next_steps(get_venv_python())


if __name__ == "__main__":
    main()
