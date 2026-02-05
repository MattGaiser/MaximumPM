from __future__ import annotations

"""Configuration management for Claude Meetings."""

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Load environment variables from .env file
load_dotenv()


class Config(BaseModel):
    """Application configuration loaded from environment variables."""

    # Recall.ai settings
    recall_api_key: str = Field(default_factory=lambda: os.getenv("RECALL_API_KEY", ""))
    recall_region: str = Field(default_factory=lambda: os.getenv("RECALL_REGION", "us-east-1"))

    # OpenAI settings (for embeddings)
    openai_api_key: str = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))

    # Anthropic settings (for summaries)
    anthropic_api_key: str = Field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))

    # Data paths
    data_dir: Path = Field(
        default_factory=lambda: Path(os.getenv("DATA_DIR", "./data")).resolve()
    )

    @property
    def sqlite_db_path(self) -> Path:
        return Path(os.getenv("SQLITE_DB_PATH", self.data_dir / "meetings.db"))

    @property
    def vector_db_path(self) -> Path:
        return Path(os.getenv("VECTOR_DB_PATH", self.data_dir / "vectors"))

    @property
    def transcripts_path(self) -> Path:
        return Path(os.getenv("TRANSCRIPTS_PATH", self.data_dir / "transcripts"))

    @property
    def recall_base_url(self) -> str:
        return f"https://{self.recall_region}.recall.ai/api/v1"

    def ensure_directories(self) -> None:
        """Create data directories if they don't exist."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.vector_db_path.mkdir(parents=True, exist_ok=True)
        self.transcripts_path.mkdir(parents=True, exist_ok=True)

    def validate_required(self) -> list[str]:
        """Check for missing required configuration. Returns list of missing keys."""
        missing = []
        if not self.recall_api_key:
            missing.append("RECALL_API_KEY")
        if not self.openai_api_key:
            missing.append("OPENAI_API_KEY")
        return missing


# Global config instance
config = Config()
