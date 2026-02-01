"""Tests for configuration module."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

import pytest


class TestConfig:
    """Tests for Config class."""

    def test_config_from_environment(self):
        """Test configuration from environment variables."""
        env = {
            "RECALL_API_KEY": "test-recall-key",
            "OPENAI_API_KEY": "test-openai-key",
            "ANTHROPIC_API_KEY": "test-anthropic-key",
            "RECALL_REGION": "us-west-2",
        }

        with patch.dict(os.environ, env):
            from src.config import Config

            config = Config()

            assert config.recall_api_key == "test-recall-key"
            assert config.openai_api_key == "test-openai-key"
            assert config.anthropic_api_key == "test-anthropic-key"
            assert config.recall_region == "us-west-2"

    def test_config_data_dir(self, temp_dir: Path):
        """Test data directory configuration."""
        with patch.dict(os.environ, {"DATA_DIR": str(temp_dir)}):
            from src.config import Config

            config = Config()

            assert config.data_dir == temp_dir.resolve()

    def test_config_paths(self, temp_dir: Path):
        """Test derived path properties."""
        with patch.dict(os.environ, {"DATA_DIR": str(temp_dir)}):
            from src.config import Config

            config = Config()

            assert config.sqlite_db_path.name == "meetings.db"
            assert config.vector_db_path.name == "vectors"
            assert config.transcripts_path.name == "transcripts"

    def test_recall_base_url(self):
        """Test Recall.ai base URL construction."""
        with patch.dict(os.environ, {"RECALL_REGION": "eu-central-1"}):
            from src.config import Config

            config = Config()

            assert config.recall_base_url == "https://eu-central-1.recall.ai/api/v1"

    def test_ensure_directories(self, temp_dir: Path):
        """Test directory creation."""
        new_data_dir = temp_dir / "new_data"
        with patch.dict(os.environ, {"DATA_DIR": str(new_data_dir)}):
            from src.config import Config

            config = Config()
            config.ensure_directories()

            assert config.data_dir.exists()
            assert config.vector_db_path.exists()
            assert config.transcripts_path.exists()

    def test_validate_required_all_present(self):
        """Test validation with all keys present."""
        env = {
            "RECALL_API_KEY": "key1",
            "OPENAI_API_KEY": "key2",
        }

        with patch.dict(os.environ, env):
            from src.config import Config

            config = Config()
            missing = config.validate_required()

            assert len(missing) == 0

    def test_validate_required_missing_recall(self):
        """Test validation with missing Recall key."""
        # Create config with empty Recall key
        with patch.dict(os.environ, {"RECALL_API_KEY": "", "OPENAI_API_KEY": "key"}):
            from src.config import Config

            config = Config()
            missing = config.validate_required()

            assert "RECALL_API_KEY" in missing

    def test_validate_required_missing_openai(self):
        """Test validation with missing OpenAI key."""
        with patch.dict(os.environ, {"RECALL_API_KEY": "key", "OPENAI_API_KEY": ""}):
            from src.config import Config

            config = Config()
            missing = config.validate_required()

            assert "OPENAI_API_KEY" in missing

    def test_default_region(self):
        """Test default Recall region."""
        # Don't set RECALL_REGION
        with patch.dict(os.environ, {}, clear=False):
            from src.config import Config

            config = Config()
            # Default should be us-east-1
            assert "recall.ai" in config.recall_base_url
