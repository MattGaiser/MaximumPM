"""Tests for TranscriptChunker."""

from __future__ import annotations

from datetime import date

import pytest

from src.pipeline.chunker import TranscriptChunker
from src.recall_client import Utterance, Word


class TestTranscriptChunker:
    """Tests for TranscriptChunker class."""

    def test_init_defaults(self):
        """Test default initialization values."""
        chunker = TranscriptChunker()
        assert chunker.window_seconds == 300
        assert chunker.overlap_seconds == 60
        assert chunker.min_chunk_words == 50
        assert chunker.max_chunk_words == 1000

    def test_init_custom_values(self):
        """Test custom initialization values."""
        chunker = TranscriptChunker(
            window_seconds=600,
            overlap_seconds=120,
            min_chunk_words=100,
            max_chunk_words=500,
        )
        assert chunker.window_seconds == 600
        assert chunker.overlap_seconds == 120
        assert chunker.min_chunk_words == 100
        assert chunker.max_chunk_words == 500

    def test_overlap_cannot_exceed_window(self):
        """Test that overlap is clamped to less than window."""
        chunker = TranscriptChunker(window_seconds=60, overlap_seconds=100)
        assert chunker.overlap_seconds < chunker.window_seconds

    def test_chunk_transcript_empty(self):
        """Test chunking empty utterance list."""
        chunker = TranscriptChunker()
        chunks = chunker.chunk_transcript(
            utterances=[],
            meeting_id="test-id",
            meeting_title="Test Meeting",
            meeting_date=date(2026, 1, 15),
        )
        assert chunks == []

    def test_chunk_transcript_basic(self, sample_utterances):
        """Test basic transcript chunking."""
        chunker = TranscriptChunker(
            window_seconds=10,
            overlap_seconds=2,
            min_chunk_words=1,
        )
        chunks = chunker.chunk_transcript(
            utterances=sample_utterances,
            meeting_id="test-meeting",
            meeting_title="Test Meeting",
            meeting_date=date(2026, 1, 15),
        )

        assert len(chunks) >= 1
        assert all(chunk.meeting_id == "test-meeting" for chunk in chunks)
        assert all(chunk.meeting_title == "Test Meeting" for chunk in chunks)
        assert all(chunk.meeting_date == date(2026, 1, 15) for chunk in chunks)

    def test_chunk_ids_are_unique(self, sample_utterances):
        """Test that chunk IDs are unique."""
        chunker = TranscriptChunker(
            window_seconds=3,
            overlap_seconds=1,
            min_chunk_words=1,
        )
        chunks = chunker.chunk_transcript(
            utterances=sample_utterances,
            meeting_id="test-meeting",
            meeting_title="Test",
            meeting_date=date(2026, 1, 15),
        )

        ids = [chunk.id for chunk in chunks]
        assert len(ids) == len(set(ids))

    def test_chunk_contains_meeting_context(self, sample_utterances):
        """Test that chunk text includes meeting context header."""
        chunker = TranscriptChunker(
            window_seconds=300,
            min_chunk_words=1,
        )
        chunks = chunker.chunk_transcript(
            utterances=sample_utterances,
            meeting_id="test-meeting",
            meeting_title="Team Standup",
            meeting_date=date(2026, 1, 15),
        )

        assert len(chunks) >= 1
        assert "Team Standup" in chunks[0].text
        assert "2026-01-15" in chunks[0].text

    def test_chunk_preserves_speaker_names(self, sample_utterances):
        """Test that chunks preserve speaker attribution."""
        chunker = TranscriptChunker(
            window_seconds=300,
            min_chunk_words=1,
        )
        chunks = chunker.chunk_transcript(
            utterances=sample_utterances,
            meeting_id="test-meeting",
            meeting_title="Test",
            meeting_date=date(2026, 1, 15),
        )

        assert len(chunks) >= 1
        # Speakers should be listed
        assert "Alice" in chunks[0].speakers
        assert "Bob" in chunks[0].speakers

    def test_chunk_time_boundaries(self):
        """Test chunk time boundaries are correct."""
        utterances = [
            Utterance(
                speaker_name="Speaker",
                words=[Word(text="Word", start=i * 10.0, end=i * 10.0 + 5.0)]
            )
            for i in range(20)  # 0-195 seconds
        ]

        chunker = TranscriptChunker(
            window_seconds=60,
            overlap_seconds=10,
            min_chunk_words=1,
        )
        chunks = chunker.chunk_transcript(
            utterances=utterances,
            meeting_id="test",
            meeting_title="Test",
            meeting_date=date(2026, 1, 15),
        )

        # Verify each chunk has valid time boundaries
        for chunk in chunks:
            assert chunk.start_time >= 0
            assert chunk.end_time > chunk.start_time

    def test_chunk_min_words_filter(self):
        """Test that chunks below min words are filtered."""
        # Create short utterances that won't meet min_chunk_words
        utterances = [
            Utterance(
                speaker_name="Speaker",
                words=[Word(text="Hi", start=0.0, end=1.0)]
            )
        ]

        chunker = TranscriptChunker(
            window_seconds=300,
            min_chunk_words=100,  # Require 100 words
        )
        chunks = chunker.chunk_transcript(
            utterances=utterances,
            meeting_id="test",
            meeting_title="Test",
            meeting_date=date(2026, 1, 15),
        )

        # Should still create at least one chunk with all content as fallback
        assert len(chunks) == 1

    def test_format_time(self):
        """Test time formatting."""
        chunker = TranscriptChunker()

        assert chunker._format_time(0) == "00:00:00"
        assert chunker._format_time(61) == "00:01:01"
        assert chunker._format_time(3661) == "01:01:01"
        assert chunker._format_time(3723) == "01:02:03"

    def test_get_primary_speaker(self, sample_utterances):
        """Test primary speaker detection."""
        chunker = TranscriptChunker()

        primary = chunker._get_primary_speaker(sample_utterances)
        # Alice has more words than Bob
        assert primary == "Alice"

    def test_get_primary_speaker_empty(self):
        """Test primary speaker with empty list."""
        chunker = TranscriptChunker()
        assert chunker._get_primary_speaker([]) is None


class TestChunkBySpeakerTurns:
    """Tests for alternative speaker-turn chunking strategy."""

    def test_chunk_by_speaker_turns_basic(self, sample_utterances):
        """Test speaker-turn based chunking."""
        chunker = TranscriptChunker()
        chunks = chunker.chunk_by_speaker_turns(
            utterances=sample_utterances,
            meeting_id="test",
            meeting_title="Test",
            meeting_date=date(2026, 1, 15),
            max_turns_per_chunk=2,
        )

        assert len(chunks) >= 1

    def test_chunk_by_speaker_turns_empty(self):
        """Test speaker-turn chunking with empty list."""
        chunker = TranscriptChunker()
        chunks = chunker.chunk_by_speaker_turns(
            utterances=[],
            meeting_id="test",
            meeting_title="Test",
            meeting_date=date(2026, 1, 15),
        )
        assert chunks == []

    def test_chunk_by_speaker_turns_preserves_speakers(self, sample_utterances):
        """Test that speaker turn chunks preserve speaker info."""
        chunker = TranscriptChunker()
        chunks = chunker.chunk_by_speaker_turns(
            utterances=sample_utterances,
            meeting_id="test",
            meeting_title="Test",
            meeting_date=date(2026, 1, 15),
            max_turns_per_chunk=10,
        )

        # All speakers should be represented
        all_speakers = set()
        for chunk in chunks:
            all_speakers.update(chunk.speakers)

        assert "Alice" in all_speakers
        assert "Bob" in all_speakers


class TestChunkingEdgeCases:
    """Edge case tests for chunking."""

    def test_single_word_utterance(self):
        """Test chunking with single word."""
        utterances = [
            Utterance(
                speaker_name="Speaker",
                words=[Word(text="Hello", start=0.0, end=1.0)]
            )
        ]

        chunker = TranscriptChunker(min_chunk_words=1)
        chunks = chunker.chunk_transcript(
            utterances=utterances,
            meeting_id="test",
            meeting_title="Test",
            meeting_date=date(2026, 1, 15),
        )

        assert len(chunks) == 1

    def test_very_long_meeting(self):
        """Test chunking a very long meeting."""
        # Create 2 hours of content
        utterances = [
            Utterance(
                speaker_name=f"Speaker{i % 3}",
                words=[
                    Word(text=f"word{j}", start=i * 60.0 + j, end=i * 60.0 + j + 0.5)
                    for j in range(50)
                ]
            )
            for i in range(120)  # 120 minutes
        ]

        chunker = TranscriptChunker(
            window_seconds=300,  # 5 minute windows
            overlap_seconds=60,
            min_chunk_words=1,
        )
        chunks = chunker.chunk_transcript(
            utterances=utterances,
            meeting_id="long-meeting",
            meeting_title="Long Meeting",
            meeting_date=date(2026, 1, 15),
        )

        # Should have multiple chunks
        assert len(chunks) > 10

    def test_overlapping_utterances(self):
        """Test handling of overlapping utterances."""
        utterances = [
            Utterance(
                speaker_name="Alice",
                words=[Word(text="Hello", start=0.0, end=2.0)]
            ),
            Utterance(
                speaker_name="Bob",
                words=[Word(text="Hi", start=1.0, end=3.0)]  # Overlaps with Alice
            ),
        ]

        chunker = TranscriptChunker(min_chunk_words=1)
        chunks = chunker.chunk_transcript(
            utterances=utterances,
            meeting_id="test",
            meeting_title="Test",
            meeting_date=date(2026, 1, 15),
        )

        assert len(chunks) >= 1
        # Both speakers should be in the chunk
        assert "Alice" in chunks[0].speakers
        assert "Bob" in chunks[0].speakers
