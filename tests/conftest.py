"""Pytest fixtures for Claude Meetings tests."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Generator
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def temp_dir() -> Generator[Path, None, None]:
    """Create a temporary directory for test data."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def mock_config(temp_dir: Path):
    """Mock the config module to use temp directories."""
    with patch("src.config.config") as mock:
        mock.data_dir = temp_dir
        mock.transcripts_path = temp_dir / "transcripts"
        mock.vector_db_path = temp_dir / "vectors"
        mock.sqlite_db_path = temp_dir / "meetings.db"
        mock.recall_api_key = "test-recall-key"
        mock.openai_api_key = "test-openai-key"
        mock.anthropic_api_key = "test-anthropic-key"
        mock.transcripts_path.mkdir(parents=True, exist_ok=True)
        mock.vector_db_path.mkdir(parents=True, exist_ok=True)
        yield mock


@pytest.fixture
def sample_transcript_data() -> list[dict]:
    """Sample transcript data for testing."""
    return [
        {
            "speaker_name": "Alice",
            "words": [
                {"text": "Hello", "start_time": 0.0, "end_time": 0.5},
                {"text": "everyone", "start_time": 0.5, "end_time": 1.0},
            ],
            "start_time": 0.0,
            "end_time": 1.0,
        },
        {
            "speaker_name": "Bob",
            "words": [
                {"text": "Hi", "start_time": 1.5, "end_time": 2.0},
                {"text": "Alice", "start_time": 2.0, "end_time": 2.5},
            ],
            "start_time": 1.5,
            "end_time": 2.5,
        },
        {
            "speaker_name": "Alice",
            "words": [
                {"text": "Let's", "start_time": 3.0, "end_time": 3.3},
                {"text": "discuss", "start_time": 3.3, "end_time": 3.7},
                {"text": "the", "start_time": 3.7, "end_time": 3.9},
                {"text": "project", "start_time": 3.9, "end_time": 4.5},
            ],
            "start_time": 3.0,
            "end_time": 4.5,
        },
    ]


@pytest.fixture
def sample_metadata() -> dict:
    """Sample meeting metadata for testing."""
    return {
        "title": "Team Standup",
        "date": date(2026, 1, 15),
        "start_time": "09:00:00",
        "duration_minutes": 30,
        "platform": "zoom",
        "participants": ["Alice", "Bob"],
    }


@pytest.fixture
def sample_meeting_id() -> str:
    """Sample meeting ID (UUID format)."""
    return "caf97e22-3580-4da5-a9f8-e64dbabf991a"


@pytest.fixture
def sample_utterances():
    """Sample Utterance objects for chunker testing."""
    from src.recall_client import Utterance, Word

    return [
        Utterance(
            speaker_name="Alice",
            words=[
                Word(text="Hello", start=0.0, end=0.5),
                Word(text="everyone", start=0.5, end=1.0),
                Word(text="welcome", start=1.0, end=1.5),
                Word(text="to", start=1.5, end=1.7),
                Word(text="the", start=1.7, end=1.9),
                Word(text="meeting", start=1.9, end=2.5),
            ],
        ),
        Utterance(
            speaker_name="Bob",
            words=[
                Word(text="Thanks", start=3.0, end=3.5),
                Word(text="Alice", start=3.5, end=4.0),
            ],
        ),
        Utterance(
            speaker_name="Alice",
            words=[
                Word(text="Let's", start=5.0, end=5.3),
                Word(text="start", start=5.3, end=5.7),
                Word(text="with", start=5.7, end=6.0),
                Word(text="updates", start=6.0, end=6.5),
            ],
        ),
    ]


@pytest.fixture
def mock_openai_client():
    """Mock OpenAI client for embedding tests."""
    mock = MagicMock()

    # Create mock embedding response
    def create_embedding(*args, **kwargs):
        input_texts = kwargs.get("input", [])
        if isinstance(input_texts, str):
            input_texts = [input_texts]

        response = MagicMock()
        response.data = [
            MagicMock(index=i, embedding=[0.1] * 1536)
            for i in range(len(input_texts))
        ]
        return response

    mock.embeddings.create = create_embedding
    return mock


@pytest.fixture
def mock_anthropic_client():
    """Mock Anthropic client for RAG tests."""
    mock = MagicMock()

    def create_message(*args, **kwargs):
        response = MagicMock()
        response.content = [MagicMock(text="This is a mock response from Claude.")]
        return response

    mock.messages.create = create_message
    return mock


@pytest.fixture
def populated_transcript_store(temp_dir: Path, sample_transcript_data, sample_metadata, sample_meeting_id):
    """TranscriptStore with some data already populated."""
    from src.db.transcript_store import TranscriptStore

    store = TranscriptStore(base_path=temp_dir / "transcripts")

    # Add a few meetings
    meetings = [
        (sample_meeting_id, sample_transcript_data, sample_metadata),
        (
            "meeting-2-abc123",
            sample_transcript_data,
            {**sample_metadata, "title": "Weekly Review", "date": date(2026, 1, 16), "participants": ["Alice", "Charlie"]},
        ),
        (
            "meeting-3-def456",
            sample_transcript_data,
            {**sample_metadata, "title": "Sprint Planning", "date": date(2026, 1, 17), "participants": ["Bob", "Charlie"]},
        ),
    ]

    for mid, data, meta in meetings:
        store.store_transcript(mid, data, meta)

    return store
