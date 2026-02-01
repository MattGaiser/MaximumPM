"""Tests for TranscriptStore."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from src.db.transcript_store import TranscriptStore


class TestTranscriptStore:
    """Tests for TranscriptStore class."""

    def test_init_creates_directory(self, temp_dir: Path):
        """Test that init creates the base directory."""
        store_path = temp_dir / "new_transcripts"
        store = TranscriptStore(base_path=store_path)
        assert store_path.exists()

    def test_store_transcript_basic(
        self, temp_dir: Path, sample_transcript_data, sample_metadata, sample_meeting_id
    ):
        """Test storing a transcript."""
        store = TranscriptStore(base_path=temp_dir / "transcripts")
        path = store.store_transcript(sample_meeting_id, sample_transcript_data, sample_metadata)

        assert path.exists()
        assert path.suffix == ".json"

    def test_store_transcript_creates_date_structure(
        self, temp_dir: Path, sample_transcript_data, sample_metadata, sample_meeting_id
    ):
        """Test that storing creates date-based directory structure."""
        store = TranscriptStore(base_path=temp_dir / "transcripts")
        store.store_transcript(sample_meeting_id, sample_transcript_data, sample_metadata)

        # Should create 2026/01/15 structure
        expected_path = temp_dir / "transcripts" / "2026" / "01" / "15"
        assert expected_path.exists()

    def test_store_transcript_creates_metadata_sidecar(
        self, temp_dir: Path, sample_transcript_data, sample_metadata, sample_meeting_id
    ):
        """Test that metadata sidecar file is created."""
        store = TranscriptStore(base_path=temp_dir / "transcripts")
        path = store.store_transcript(sample_meeting_id, sample_transcript_data, sample_metadata)

        meta_path = path.parent / f"{path.stem}.meta.json"
        assert meta_path.exists()

        meta = json.loads(meta_path.read_text())
        assert meta["title"] == sample_metadata["title"]
        assert meta["id"] == sample_meeting_id

    def test_get_transcript(
        self, temp_dir: Path, sample_transcript_data, sample_metadata, sample_meeting_id
    ):
        """Test retrieving a stored transcript."""
        store = TranscriptStore(base_path=temp_dir / "transcripts")
        store.store_transcript(sample_meeting_id, sample_transcript_data, sample_metadata)

        retrieved = store.get_transcript(sample_meeting_id)
        assert retrieved == sample_transcript_data

    def test_get_transcript_not_found(self, temp_dir: Path):
        """Test retrieving non-existent transcript returns None."""
        store = TranscriptStore(base_path=temp_dir / "transcripts")
        result = store.get_transcript("nonexistent-id")
        assert result is None

    def test_get_metadata(
        self, temp_dir: Path, sample_transcript_data, sample_metadata, sample_meeting_id
    ):
        """Test retrieving meeting metadata."""
        store = TranscriptStore(base_path=temp_dir / "transcripts")
        store.store_transcript(sample_meeting_id, sample_transcript_data, sample_metadata)

        meta = store.get_metadata(sample_meeting_id)
        assert meta is not None
        assert meta["title"] == sample_metadata["title"]
        assert "participants" in meta

    def test_find_by_participant(self, populated_transcript_store):
        """Test finding meetings by participant."""
        store = populated_transcript_store

        # Alice is in first two meetings
        alice_meetings = store.find_by_participant("Alice")
        assert len(alice_meetings) == 2

        # Bob is in first and third meetings
        bob_meetings = store.find_by_participant("Bob")
        assert len(bob_meetings) == 2

        # Charlie is in second and third meetings
        charlie_meetings = store.find_by_participant("Charlie")
        assert len(charlie_meetings) == 2

    def test_find_by_participant_partial_match(self, populated_transcript_store):
        """Test partial matching for participant search."""
        store = populated_transcript_store

        # "ali" should match "Alice"
        meetings = store.find_by_participant("ali")
        assert len(meetings) == 2

    def test_find_by_participant_case_insensitive(self, populated_transcript_store):
        """Test case-insensitive participant matching."""
        store = populated_transcript_store

        meetings_lower = store.find_by_participant("alice")
        meetings_upper = store.find_by_participant("ALICE")
        assert len(meetings_lower) == len(meetings_upper)

    def test_find_by_date(self, populated_transcript_store):
        """Test finding meetings by date."""
        store = populated_transcript_store

        meetings = store.find_by_date(date(2026, 1, 15))
        assert len(meetings) == 1

    def test_find_by_date_range(self, populated_transcript_store):
        """Test finding meetings by date range."""
        store = populated_transcript_store

        meetings = store.find_by_date_range(date(2026, 1, 15), date(2026, 1, 17))
        assert len(meetings) == 3

        meetings = store.find_by_date_range(date(2026, 1, 16), date(2026, 1, 16))
        assert len(meetings) == 1

    def test_get_all_participants(self, populated_transcript_store):
        """Test getting all participants with counts."""
        store = populated_transcript_store

        participants = store.get_all_participants()
        assert "Alice" in participants
        assert "Bob" in participants
        assert "Charlie" in participants
        assert participants["Alice"] == 2
        assert participants["Bob"] == 2
        assert participants["Charlie"] == 2

    def test_get_participant_stats(self, populated_transcript_store):
        """Test getting participant statistics."""
        store = populated_transcript_store

        stats = store.get_participant_stats()
        assert len(stats) == 3
        # Should be sorted by meeting count
        assert all(s["meeting_count"] >= 1 for s in stats)

    def test_search_meetings_by_participant(self, populated_transcript_store):
        """Test searching meetings with participant filter."""
        store = populated_transcript_store

        results = store.search_meetings(participant="Alice")
        assert len(results) == 2
        assert all("Alice" in r["participants"] for r in results)

    def test_search_meetings_by_date_range(self, populated_transcript_store):
        """Test searching meetings with date filter."""
        store = populated_transcript_store

        results = store.search_meetings(
            start_date=date(2026, 1, 16),
            end_date=date(2026, 1, 17)
        )
        assert len(results) == 2

    def test_search_meetings_by_title(self, populated_transcript_store):
        """Test searching meetings by title."""
        store = populated_transcript_store

        results = store.search_meetings(title_contains="Sprint")
        assert len(results) == 1
        assert "Sprint" in results[0]["title"]

    def test_search_meetings_combined_filters(self, populated_transcript_store):
        """Test searching with multiple filters."""
        store = populated_transcript_store

        results = store.search_meetings(
            participant="Alice",
            start_date=date(2026, 1, 16)
        )
        assert len(results) == 1

    def test_transcript_exists(
        self, temp_dir: Path, sample_transcript_data, sample_metadata, sample_meeting_id
    ):
        """Test checking if transcript exists."""
        store = TranscriptStore(base_path=temp_dir / "transcripts")

        assert not store.transcript_exists(sample_meeting_id)

        store.store_transcript(sample_meeting_id, sample_transcript_data, sample_metadata)
        assert store.transcript_exists(sample_meeting_id)

    def test_short_id_uuid(self, temp_dir: Path):
        """Test short ID generation for UUID."""
        store = TranscriptStore(base_path=temp_dir / "transcripts")

        uuid = "caf97e22-3580-4da5-a9f8-e64dbabf991a"
        short = store._short_id(uuid)
        assert short == "caf97e22"

    def test_short_id_non_uuid(self, temp_dir: Path):
        """Test short ID generation for non-UUID."""
        store = TranscriptStore(base_path=temp_dir / "transcripts")

        non_uuid = "some-random-string"
        short = store._short_id(non_uuid)
        assert len(short) == 12  # MD5 hash prefix

    def test_index_persistence(
        self, temp_dir: Path, sample_transcript_data, sample_metadata, sample_meeting_id
    ):
        """Test that index persists across store instances."""
        store_path = temp_dir / "transcripts"

        # Create store and add meeting
        store1 = TranscriptStore(base_path=store_path)
        store1.store_transcript(sample_meeting_id, sample_transcript_data, sample_metadata)

        # Create new store instance
        store2 = TranscriptStore(base_path=store_path)
        assert store2.transcript_exists(sample_meeting_id)
        assert store2.get_transcript(sample_meeting_id) is not None

    def test_store_transcript_extracts_participants(self, temp_dir: Path):
        """Test that participants are extracted from transcript if not provided."""
        store = TranscriptStore(base_path=temp_dir / "transcripts")

        transcript_data = [
            {"speaker_name": "Speaker1", "words": [{"text": "hello"}]},
            {"speaker_name": "Speaker2", "words": [{"text": "hi"}]},
        ]
        metadata = {"title": "Test", "date": date(2026, 1, 15)}

        store.store_transcript("test-id-123", transcript_data, metadata)
        meta = store.get_metadata("test-id-123")

        assert "Speaker1" in meta["participants"]
        assert "Speaker2" in meta["participants"]

    def test_store_transcript_string_date(self, temp_dir: Path, sample_transcript_data):
        """Test storing with string date in metadata."""
        store = TranscriptStore(base_path=temp_dir / "transcripts")

        metadata = {
            "title": "Test Meeting",
            "date": "2026-01-20",
            "participants": ["Test User"],
        }

        path = store.store_transcript("test-string-date", sample_transcript_data, metadata)
        assert path.exists()

        expected_path = temp_dir / "transcripts" / "2026" / "01" / "20"
        assert expected_path.exists()


class TestTranscriptStoreMigration:
    """Tests for legacy transcript migration."""

    def test_migrate_legacy_transcripts(self, temp_dir: Path, sample_transcript_data):
        """Test migrating flat transcript files."""
        store_path = temp_dir / "transcripts"
        store_path.mkdir(parents=True, exist_ok=True)

        # Create legacy flat file
        legacy_id = "legacy-meeting-123"
        legacy_file = store_path / f"{legacy_id}.json"
        legacy_file.write_text(json.dumps(sample_transcript_data))

        store = TranscriptStore(base_path=store_path)
        migrated_count = store.migrate_legacy_transcripts()

        assert migrated_count == 1
        assert store.transcript_exists(legacy_id)

    def test_migrate_skips_index_file(self, temp_dir: Path):
        """Test that migration skips index.json."""
        store_path = temp_dir / "transcripts"
        store_path.mkdir(parents=True, exist_ok=True)

        # Create index file
        (store_path / "index.json").write_text("{}")

        store = TranscriptStore(base_path=store_path)
        migrated_count = store.migrate_legacy_transcripts()

        assert migrated_count == 0

    def test_get_transcript_falls_back_to_legacy(self, temp_dir: Path, sample_transcript_data):
        """Test that get_transcript checks legacy location."""
        store_path = temp_dir / "transcripts"
        store_path.mkdir(parents=True, exist_ok=True)

        legacy_id = "legacy-flat-file"
        legacy_file = store_path / f"{legacy_id}.json"
        legacy_file.write_text(json.dumps(sample_transcript_data))

        store = TranscriptStore(base_path=store_path)
        retrieved = store.get_transcript(legacy_id)

        assert retrieved == sample_transcript_data
