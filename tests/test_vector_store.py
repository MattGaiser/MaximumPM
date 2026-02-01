"""Tests for VectorStore."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from src.db.vector_store import Chunk, SearchResult, VectorStore


class TestChunk:
    """Tests for Chunk dataclass."""

    def test_chunk_creation(self):
        """Test creating a Chunk."""
        chunk = Chunk(
            id="meeting-1_0",
            meeting_id="meeting-1",
            meeting_title="Test Meeting",
            meeting_date=date(2026, 1, 15),
            speaker="Alice",
            speakers=["Alice", "Bob"],
            text="Hello everyone",
            start_time=0.0,
            end_time=30.0,
            chunk_index=0,
        )

        assert chunk.id == "meeting-1_0"
        assert chunk.meeting_id == "meeting-1"
        assert chunk.embedding is None

    def test_chunk_with_embedding(self):
        """Test Chunk with embedding."""
        embedding = [0.1] * 1536
        chunk = Chunk(
            id="meeting-1_0",
            meeting_id="meeting-1",
            meeting_title="Test",
            meeting_date=date(2026, 1, 15),
            text="Hello",
            start_time=0.0,
            end_time=10.0,
            chunk_index=0,
            embedding=embedding,
        )

        assert chunk.embedding is not None
        assert len(chunk.embedding) == 1536

    def test_chunk_to_dict(self):
        """Test converting Chunk to dictionary."""
        chunk = Chunk(
            id="meeting-1_0",
            meeting_id="meeting-1",
            meeting_title="Test",
            meeting_date=date(2026, 1, 15),
            speaker="Alice",
            speakers=["Alice"],
            text="Hello",
            start_time=0.0,
            end_time=10.0,
            chunk_index=0,
            embedding=[0.1] * 1536,
        )

        d = chunk.to_dict()
        assert d["id"] == "meeting-1_0"
        assert d["meeting_date"] == "2026-01-15"
        assert d["vector"] == chunk.embedding


class TestVectorStore:
    """Tests for VectorStore class."""

    def test_init_creates_directory(self, temp_dir: Path):
        """Test that init creates the database directory."""
        db_path = temp_dir / "vectors"
        store = VectorStore(db_path=db_path)
        assert db_path.exists()

    def test_add_chunks(self, temp_dir: Path):
        """Test adding chunks to the store."""
        store = VectorStore(db_path=temp_dir / "vectors")

        chunks = [
            Chunk(
                id="meeting-1_0",
                meeting_id="meeting-1",
                meeting_title="Test",
                meeting_date=date(2026, 1, 15),
                text="Hello",
                start_time=0.0,
                end_time=10.0,
                chunk_index=0,
                embedding=[0.1] * 1536,
            )
        ]

        count = store.add_chunks(chunks)
        assert count == 1

    def test_add_chunks_without_embedding_fails(self, temp_dir: Path):
        """Test that adding chunks without embeddings raises error."""
        store = VectorStore(db_path=temp_dir / "vectors")

        chunks = [
            Chunk(
                id="meeting-1_0",
                meeting_id="meeting-1",
                meeting_title="Test",
                meeting_date=date(2026, 1, 15),
                text="Hello",
                start_time=0.0,
                end_time=10.0,
                chunk_index=0,
                # No embedding
            )
        ]

        with pytest.raises(ValueError, match="no embedding"):
            store.add_chunks(chunks)

    def test_add_empty_chunks(self, temp_dir: Path):
        """Test adding empty chunk list."""
        store = VectorStore(db_path=temp_dir / "vectors")
        count = store.add_chunks([])
        assert count == 0

    def test_search_returns_results(self, temp_dir: Path):
        """Test that search returns results."""
        store = VectorStore(db_path=temp_dir / "vectors")

        # Add some chunks
        chunks = [
            Chunk(
                id=f"meeting-1_{i}",
                meeting_id="meeting-1",
                meeting_title="Test Meeting",
                meeting_date=date(2026, 1, 15),
                text=f"Content {i}",
                start_time=i * 10.0,
                end_time=(i + 1) * 10.0,
                chunk_index=i,
                embedding=[0.1 + 0.01 * i] * 1536,
            )
            for i in range(5)
        ]
        store.add_chunks(chunks)

        # Search
        query_embedding = [0.1] * 1536
        results = store.search(query_embedding, limit=3)

        assert isinstance(results, list)
        # LanceDB should return some results
        assert all(isinstance(r, SearchResult) for r in results)

    def test_delete_meeting_chunks(self, temp_dir: Path):
        """Test deleting chunks for a meeting."""
        store = VectorStore(db_path=temp_dir / "vectors")

        chunks = [
            Chunk(
                id=f"meeting-1_{i}",
                meeting_id="meeting-1",
                meeting_title="Test",
                meeting_date=date(2026, 1, 15),
                text=f"Content {i}",
                start_time=0.0,
                end_time=10.0,
                chunk_index=i,
                embedding=[0.1] * 1536,
            )
            for i in range(3)
        ]
        store.add_chunks(chunks)

        deleted = store.delete_meeting_chunks("meeting-1")
        assert deleted == 3

    def test_has_meeting(self, temp_dir: Path):
        """Test checking if meeting exists."""
        store = VectorStore(db_path=temp_dir / "vectors")

        assert not store.has_meeting("meeting-1")

        store.add_chunks([
            Chunk(
                id="meeting-1_0",
                meeting_id="meeting-1",
                meeting_title="Test",
                meeting_date=date(2026, 1, 15),
                text="Content",
                start_time=0.0,
                end_time=10.0,
                chunk_index=0,
                embedding=[0.1] * 1536,
            )
        ])

        assert store.has_meeting("meeting-1")
        assert not store.has_meeting("meeting-2")

    def test_stats(self, temp_dir: Path):
        """Test getting vector store statistics."""
        store = VectorStore(db_path=temp_dir / "vectors")

        # Add chunks from multiple meetings
        chunks = [
            Chunk(
                id=f"m{m}_{c}",
                meeting_id=f"meeting-{m}",
                meeting_title=f"Meeting {m}",
                meeting_date=date(2026, 1, 15),
                text="Content",
                start_time=0.0,
                end_time=10.0,
                chunk_index=c,
                embedding=[0.1] * 1536,
            )
            for m in range(3)
            for c in range(4)
        ]
        store.add_chunks(chunks)

        stats = store.stats()
        assert stats["total_chunks"] == 12
        assert stats["unique_meetings"] == 3

    def test_get_chunks_for_meeting_returns_chunks(self, temp_dir: Path):
        """Test retrieving chunks for a meeting."""
        store = VectorStore(db_path=temp_dir / "vectors")

        chunks = [
            Chunk(
                id=f"meeting-1_{i}",
                meeting_id="meeting-1",
                meeting_title="Test",
                meeting_date=date(2026, 1, 15),
                text=f"Content {i}",
                start_time=i * 10.0,
                end_time=(i + 1) * 10.0,
                chunk_index=i,
                embedding=[0.1] * 1536,
            )
            for i in range(3)
        ]
        store.add_chunks(chunks)

        retrieved = store.get_chunks_for_meeting("meeting-1")
        assert len(retrieved) == 3

    def test_get_chunks_for_meeting_sorted_by_index(self, temp_dir: Path):
        """Test that chunks are sorted by index."""
        store = VectorStore(db_path=temp_dir / "vectors")

        # Add chunks in reverse order
        chunks = [
            Chunk(
                id=f"meeting-1_{i}",
                meeting_id="meeting-1",
                meeting_title="Test",
                meeting_date=date(2026, 1, 15),
                text=f"Content {i}",
                start_time=i * 10.0,
                end_time=(i + 1) * 10.0,
                chunk_index=i,
                embedding=[0.1] * 1536,
            )
            for i in [2, 0, 1]  # Out of order
        ]
        store.add_chunks(chunks)

        retrieved = store.get_chunks_for_meeting("meeting-1")
        indices = [c.chunk_index for c in retrieved]
        assert indices == sorted(indices)

    def test_create_fts_index(self, temp_dir: Path):
        """Test creating full-text search index."""
        store = VectorStore(db_path=temp_dir / "vectors")

        chunks = [
            Chunk(
                id="meeting-1_0",
                meeting_id="meeting-1",
                meeting_title="Test",
                meeting_date=date(2026, 1, 15),
                text="The quick brown fox",
                start_time=0.0,
                end_time=10.0,
                chunk_index=0,
                embedding=[0.1] * 1536,
            )
        ]
        store.add_chunks(chunks)

        # Should not raise
        store.create_fts_index()


class TestSearchResult:
    """Tests for SearchResult dataclass."""

    def test_search_result_creation(self):
        """Test creating a SearchResult."""
        chunk = Chunk(
            id="meeting-1_0",
            meeting_id="meeting-1",
            meeting_title="Test",
            meeting_date=date(2026, 1, 15),
            text="Content",
            start_time=0.0,
            end_time=10.0,
            chunk_index=0,
        )

        result = SearchResult(chunk=chunk, score=0.95)
        assert result.chunk == chunk
        assert result.score == 0.95
