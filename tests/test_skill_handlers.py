"""Tests for skill handlers."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


class TestSetupCheck:
    """Tests for setup status checking."""

    def test_check_setup_status_complete(self, temp_dir: Path):
        """Test setup status when fully configured."""
        # Create venv directory
        venv_dir = temp_dir / ".venv"
        venv_dir.mkdir()

        # Create .env with all keys
        env_file = temp_dir / ".env"
        env_file.write_text("""
RECALL_API_KEY=real-recall-key
OPENAI_API_KEY=sk-real-openai-key
ANTHROPIC_API_KEY=sk-ant-real-anthropic-key
""")

        with patch("skill.handlers.setup_check.get_project_root", return_value=temp_dir):
            from skill.handlers.setup_check import check_setup_status

            status = check_setup_status()

            assert status.is_complete
            assert status.venv_exists
            assert status.env_file_exists
            assert status.recall_key_set
            assert status.openai_key_set
            assert status.anthropic_key_set
            assert len(status.missing_items) == 0

    def test_check_setup_status_missing_venv(self, temp_dir: Path):
        """Test setup status when venv is missing."""
        env_file = temp_dir / ".env"
        env_file.write_text("RECALL_API_KEY=key")

        with patch("skill.handlers.setup_check.get_project_root", return_value=temp_dir):
            from skill.handlers.setup_check import check_setup_status

            status = check_setup_status()

            assert not status.is_complete
            assert not status.venv_exists
            assert "Virtual environment" in str(status.missing_items)

    def test_check_setup_status_missing_env_file(self, temp_dir: Path):
        """Test setup status when .env is missing."""
        venv_dir = temp_dir / ".venv"
        venv_dir.mkdir()

        with patch("skill.handlers.setup_check.get_project_root", return_value=temp_dir):
            from skill.handlers.setup_check import check_setup_status

            status = check_setup_status()

            assert not status.is_complete
            assert not status.env_file_exists

    def test_check_setup_status_missing_keys(self, temp_dir: Path):
        """Test setup status with missing API keys."""
        venv_dir = temp_dir / ".venv"
        venv_dir.mkdir()

        env_file = temp_dir / ".env"
        env_file.write_text("RECALL_API_KEY=real-key")

        with patch("skill.handlers.setup_check.get_project_root", return_value=temp_dir):
            from skill.handlers.setup_check import check_setup_status

            status = check_setup_status()

            assert not status.is_complete
            assert status.recall_key_set
            assert not status.openai_key_set
            assert not status.anthropic_key_set

    def test_placeholder_keys_not_counted(self, temp_dir: Path):
        """Test that placeholder keys are not counted as set."""
        venv_dir = temp_dir / ".venv"
        venv_dir.mkdir()

        env_file = temp_dir / ".env"
        env_file.write_text("""
RECALL_API_KEY=your-recall-api-key-here
OPENAI_API_KEY=your-openai-key
ANTHROPIC_API_KEY=sk-ant-real-key
""")

        with patch("skill.handlers.setup_check.get_project_root", return_value=temp_dir):
            from skill.handlers.setup_check import check_setup_status

            status = check_setup_status()

            assert not status.recall_key_set  # Has "your-" placeholder
            assert not status.openai_key_set  # Has "your-" placeholder
            assert status.anthropic_key_set  # Real key


class TestSetupHandler:
    """Tests for setup command handler."""

    def test_handle_setup_check(self, temp_dir: Path):
        """Test setup --check command."""
        venv_dir = temp_dir / ".venv"
        venv_dir.mkdir()

        env_file = temp_dir / ".env"
        env_file.write_text("""
RECALL_API_KEY=real-key
OPENAI_API_KEY=sk-real
ANTHROPIC_API_KEY=sk-ant-real
""")

        with patch("skill.handlers.setup_check.get_project_root", return_value=temp_dir):
            with patch("skill.handlers.setup_handler.get_project_root", return_value=temp_dir):
                from skill.handlers.setup_handler import handle_setup

                result = handle_setup(["--check"])

                assert "complete" in result.lower() or "ready" in result.lower()

    def test_handle_setup_wizard(self, temp_dir: Path):
        """Test setup --wizard command."""
        with patch("skill.handlers.setup_check.get_project_root", return_value=temp_dir):
            with patch("skill.handlers.setup_handler.get_project_root", return_value=temp_dir):
                from skill.handlers.setup_handler import handle_setup

                result = handle_setup(["--wizard"])

                # Should provide setup instructions
                assert "Step" in result or "Wizard" in result

    def test_handle_set_key_recall(self, temp_dir: Path):
        """Test setting Recall API key."""
        venv_dir = temp_dir / ".venv"
        venv_dir.mkdir()

        with patch("skill.handlers.setup_check.get_project_root", return_value=temp_dir):
            with patch("skill.handlers.setup_handler.get_project_root", return_value=temp_dir):
                from skill.handlers.setup_handler import handle_setup

                result = handle_setup(["--key", "recall", "test-recall-key-12345"])

                assert "saved" in result.lower() or "✓" in result

                # Verify key was written
                env_content = (temp_dir / ".env").read_text()
                assert "test-recall-key-12345" in env_content

    def test_handle_set_key_invalid_type(self, temp_dir: Path):
        """Test setting invalid key type."""
        with patch("skill.handlers.setup_check.get_project_root", return_value=temp_dir):
            with patch("skill.handlers.setup_handler.get_project_root", return_value=temp_dir):
                from skill.handlers.setup_handler import handle_setup

                result = handle_setup(["--key", "invalid", "value"])

                assert "unknown" in result.lower()


class TestParticipantsHandler:
    """Tests for participants command handler."""

    def test_handle_participants_with_data(self):
        """Test participants command with existing data."""
        mock_search = MagicMock()
        mock_search.list_participants.return_value = [
            {"name": "Alice", "meeting_count": 5},
            {"name": "Bob", "meeting_count": 3},
        ]

        with patch("skill.handlers.participants_handler.MeetingSearch", return_value=mock_search):
            from skill.handlers.participants_handler import handle_participants

            result = handle_participants([])

            assert "Alice" in result
            assert "Bob" in result
            assert "5" in result  # Alice's count

    def test_handle_participants_empty(self):
        """Test participants command with no data."""
        mock_search = MagicMock()
        mock_search.list_participants.return_value = []

        with patch("skill.handlers.participants_handler.MeetingSearch", return_value=mock_search):
            from skill.handlers.participants_handler import handle_participants

            result = handle_participants([])

            assert "no participants" in result.lower() or "sync" in result.lower()

    def test_handle_participants_with_limit(self):
        """Test participants command with limit."""
        mock_search = MagicMock()
        mock_search.list_participants.return_value = [{"name": "Test", "meeting_count": 1}]

        with patch("skill.handlers.participants_handler.MeetingSearch", return_value=mock_search):
            from skill.handlers.participants_handler import handle_participants

            handle_participants(["--limit", "10"])

            mock_search.list_participants.assert_called_once_with(limit=10)


class TestListHandler:
    """Tests for list command handler."""

    def test_handle_list_basic(self):
        """Test basic list command."""
        mock_meeting = MagicMock()
        mock_meeting.title = "Team Standup"
        mock_meeting.meeting_date = "2026-01-15"
        mock_meeting.platform = "zoom"
        mock_meeting.participants = ["Alice", "Bob"]
        mock_meeting.duration_minutes = 30
        mock_meeting.summary = None
        mock_meeting.id = "meeting-1"

        mock_search = MagicMock()
        mock_search.search_meetings.return_value = [mock_meeting]

        with patch("skill.handlers.list_handler.MeetingSearch", return_value=mock_search):
            from skill.handlers.list_handler import handle_list

            result = handle_list([])

            assert "Team Standup" in result

    def test_handle_list_empty(self):
        """Test list with no meetings."""
        mock_search = MagicMock()
        mock_search.search_meetings.return_value = []

        with patch("skill.handlers.list_handler.MeetingSearch", return_value=mock_search):
            from skill.handlers.list_handler import handle_list

            result = handle_list([])

            assert "no meetings" in result.lower()


class TestStatsHandler:
    """Tests for stats command handler."""

    def test_handle_stats(self):
        """Test stats command."""
        mock_meeting_store = MagicMock()
        mock_meeting_store.stats.return_value = {
            "total_meetings": 10,
            "meetings_last_7_days": 5,
            "by_platform": {"zoom": 7, "google_meet": 3},
        }
        mock_meeting_store.get_last_sync_time.return_value = None

        mock_vector_store = MagicMock()
        mock_vector_store.stats.return_value = {
            "total_chunks": 100,
            "unique_meetings": 10,
        }

        with patch("skill.handlers.stats_handler.MeetingStore", return_value=mock_meeting_store):
            with patch("skill.handlers.stats_handler.VectorStore", return_value=mock_vector_store):
                from skill.handlers.stats_handler import handle_stats

                result = handle_stats([])

                assert "10" in result
                assert "Statistics" in result or "meeting" in result.lower()


class TestSearchHandler:
    """Tests for search command handler."""

    def test_handle_search_requires_query(self):
        """Test that search requires a query."""
        from skill.handlers.search_handler import handle_search

        result = handle_search([])

        assert "usage" in result.lower() or "query" in result.lower() or "search" in result.lower()

    def test_handle_search_with_query(self):
        """Test search with query."""
        mock_chunk = MagicMock()
        mock_chunk.text = "We discussed the roadmap"
        mock_chunk.meeting_title = "Planning"
        mock_chunk.meeting_date = "2026-01-15"

        mock_result = MagicMock()
        mock_result.chunk = mock_chunk
        mock_result.score = 0.9

        mock_search = MagicMock()
        mock_search.search_transcripts.return_value = [mock_result]

        with patch("skill.handlers.search_handler.MeetingSearch", return_value=mock_search):
            from skill.handlers.search_handler import handle_search

            result = handle_search(["roadmap"])

            mock_search.search_transcripts.assert_called()
            assert "roadmap" in result or "Planning" in result


class TestHelpOutput:
    """Tests for help command."""

    def test_help_text_exists(self):
        """Test that help text is defined."""
        from skill.run import HELP_TEXT

        assert HELP_TEXT
        assert "Commands" in HELP_TEXT
        assert "/meetings" in HELP_TEXT


class TestRunScript:
    """Tests for the main run.py script."""

    def test_handlers_dict_exists(self):
        """Test that HANDLERS dictionary is defined."""
        from skill.run import HANDLERS

        assert isinstance(HANDLERS, dict)
        assert len(HANDLERS) > 0

    def test_essential_commands_registered(self):
        """Test that essential commands are registered."""
        from skill.run import HANDLERS

        essential_commands = ["setup", "sync", "search", "list", "participants"]
        for cmd in essential_commands:
            assert cmd in HANDLERS, f"Command '{cmd}' not found in HANDLERS"

    def test_setup_exempt_commands(self):
        """Test that setup-exempt commands are defined."""
        from skill.run import SETUP_EXEMPT_COMMANDS

        assert "setup" in SETUP_EXEMPT_COMMANDS
        assert "help" in SETUP_EXEMPT_COMMANDS
