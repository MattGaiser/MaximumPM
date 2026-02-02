from __future__ import annotations

"""LanceDB vector storage for meeting transcript chunks."""

from datetime import date, datetime
from pathlib import Path
from typing import Any

import lancedb
import pyarrow as pa
from pydantic import BaseModel, Field

from ..config import config


def _clean_value(value, default=None):
    """Clean a value from LanceDB, converting NaN/None to default."""
    import pandas as pd
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return default
    return value


class Chunk(BaseModel):
    """A chunk of transcript text with embedding."""

    id: str  # Format: {meeting_id}_{chunk_index}
    meeting_id: str
    meeting_title: str
    meeting_date: date
    speaker: str | None = None  # Primary speaker in this chunk, if identifiable
    speakers: list[str] = Field(default_factory=list)  # All speakers in chunk
    text: str
    start_time: float  # Seconds from meeting start
    end_time: float
    chunk_index: int
    embedding: list[float] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for LanceDB storage."""
        return {
            "id": self.id,
            "meeting_id": self.meeting_id,
            "meeting_title": self.meeting_title,
            "meeting_date": self.meeting_date.isoformat(),
            "speaker": self.speaker,
            "speakers": self.speakers,
            "text": self.text,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "chunk_index": self.chunk_index,
            "vector": self.embedding,
        }


class SearchResult(BaseModel):
    """A search result from the vector store."""

    chunk: Chunk
    score: float  # Distance/similarity score


class VectorStore:
    """LanceDB-based vector storage for transcript chunks."""

    TABLE_NAME = "chunks"

    # Schema for the chunks table
    SCHEMA = pa.schema([
        pa.field("id", pa.string()),
        pa.field("meeting_id", pa.string()),
        pa.field("meeting_title", pa.string()),
        pa.field("meeting_date", pa.string()),
        pa.field("speaker", pa.string()),
        pa.field("speakers", pa.list_(pa.string())),
        pa.field("text", pa.string()),
        pa.field("start_time", pa.float64()),
        pa.field("end_time", pa.float64()),
        pa.field("chunk_index", pa.int32()),
        pa.field("vector", pa.list_(pa.float32(), 1536)),  # OpenAI embedding dimension
    ])

    def __init__(self, db_path: Path | None = None, embedding_dim: int = 1536):
        self.db_path = db_path or config.vector_db_path
        self.db_path.mkdir(parents=True, exist_ok=True)
        self.embedding_dim = embedding_dim
        self._db = lancedb.connect(str(self.db_path))
        self._ensure_table()

    def _ensure_table(self) -> None:
        """Ensure the chunks table exists."""
        try:
            response = self._db.list_tables()
            # Handle both old (list) and new (ListTablesResponse) API
            if hasattr(response, 'tables'):
                existing_tables = response.tables
            else:
                existing_tables = response
        except AttributeError:
            # Fallback for older LanceDB versions
            existing_tables = self._db.table_names()
        if self.TABLE_NAME not in existing_tables:
            # Create empty table with schema
            schema = pa.schema([
                pa.field("id", pa.string()),
                pa.field("meeting_id", pa.string()),
                pa.field("meeting_title", pa.string()),
                pa.field("meeting_date", pa.string()),
                pa.field("speaker", pa.string()),
                pa.field("speakers", pa.list_(pa.string())),
                pa.field("text", pa.string()),
                pa.field("start_time", pa.float64()),
                pa.field("end_time", pa.float64()),
                pa.field("chunk_index", pa.int32()),
                pa.field("vector", pa.list_(pa.float32(), self.embedding_dim)),
            ])
            self._db.create_table(self.TABLE_NAME, schema=schema)

    @property
    def _table(self):
        """Get the chunks table."""
        return self._db.open_table(self.TABLE_NAME)

    def add_chunks(self, chunks: list[Chunk]) -> int:
        """
        Add chunks to the vector store.

        Args:
            chunks: List of Chunk objects with embeddings

        Returns:
            Number of chunks added
        """
        if not chunks:
            return 0

        # Validate all chunks have embeddings
        for chunk in chunks:
            if chunk.embedding is None:
                raise ValueError(f"Chunk {chunk.id} has no embedding")

        data = [chunk.to_dict() for chunk in chunks]
        self._table.add(data)
        return len(data)

    def search(
        self,
        query_embedding: list[float],
        limit: int = 10,
        meeting_id: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        speaker: str | None = None,
    ) -> list[SearchResult]:
        """
        Search for similar chunks using vector similarity.

        Args:
            query_embedding: The embedding vector of the query
            limit: Maximum number of results
            meeting_id: Filter to a specific meeting
            start_date: Filter to meetings on or after this date
            end_date: Filter to meetings on or before this date
            speaker: Filter to chunks with this speaker

        Returns:
            List of SearchResult objects ordered by similarity
        """
        query = self._table.search(query_embedding).limit(limit)

        # Apply filters
        filters = []
        if meeting_id:
            filters.append(f"meeting_id = '{meeting_id}'")
        if start_date:
            filters.append(f"meeting_date >= '{start_date.isoformat()}'")
        if end_date:
            filters.append(f"meeting_date <= '{end_date.isoformat()}'")
        # Speaker filter uses LIKE for partial matching (e.g., "Owen" matches "Owen Sem")
        if speaker:
            # Escape single quotes in speaker name
            speaker_escaped = speaker.replace("'", "''")
            filters.append(f"text LIKE '%{speaker_escaped}%'")

        if filters:
            query = query.where(" AND ".join(filters))

        results = query.to_pandas()

        search_results = []
        for _, row in results.iterrows():
            chunk = Chunk(
                id=row["id"],
                meeting_id=row["meeting_id"],
                meeting_title=row["meeting_title"],
                meeting_date=date.fromisoformat(row["meeting_date"]),
                speaker=_clean_value(row["speaker"]),
                speakers=_clean_value(row["speakers"], []),
                text=row["text"],
                start_time=row["start_time"],
                end_time=row["end_time"],
                chunk_index=row["chunk_index"],
                embedding=None,  # Don't return embeddings in search results
            )
            search_results.append(SearchResult(chunk=chunk, score=row["_distance"]))

        return search_results

    def get_chunks_for_meeting(self, meeting_id: str) -> list[Chunk]:
        """Get all chunks for a specific meeting, ordered by chunk index."""
        results = (
            self._table.search()
            .where(f"meeting_id = '{meeting_id}'")
            .limit(1000)
            .to_pandas()
        )

        chunks = []
        for _, row in results.iterrows():
            chunks.append(
                Chunk(
                    id=row["id"],
                    meeting_id=row["meeting_id"],
                    meeting_title=row["meeting_title"],
                    meeting_date=date.fromisoformat(row["meeting_date"]),
                    speaker=_clean_value(row["speaker"]),
                    speakers=_clean_value(row["speakers"], []),
                    text=row["text"],
                    start_time=row["start_time"],
                    end_time=row["end_time"],
                    chunk_index=row["chunk_index"],
                    embedding=None,
                )
            )

        return sorted(chunks, key=lambda c: c.chunk_index)

    def delete_meeting_chunks(self, meeting_id: str) -> int:
        """Delete all chunks for a meeting. Returns number deleted."""
        # LanceDB delete requires a predicate
        initial_count = self._table.count_rows()
        self._table.delete(f"meeting_id = '{meeting_id}'")
        final_count = self._table.count_rows()
        return initial_count - final_count

    def has_meeting(self, meeting_id: str) -> bool:
        """Check if chunks exist for a meeting."""
        results = (
            self._table.search()
            .where(f"meeting_id = '{meeting_id}'")
            .limit(1)
            .to_pandas()
        )
        return len(results) > 0

    def stats(self) -> dict[str, Any]:
        """Get vector store statistics."""
        total_chunks = self._table.count_rows()

        # Get unique meetings
        df = self._table.to_pandas()
        unique_meetings = df["meeting_id"].nunique() if len(df) > 0 else 0

        return {
            "total_chunks": total_chunks,
            "unique_meetings": unique_meetings,
        }

    def create_fts_index(self) -> None:
        """Create full-text search index for hybrid search."""
        try:
            self._table.create_fts_index("text", replace=True)
        except Exception:
            # FTS index might already exist or not be supported
            pass

    def hybrid_search(
        self,
        query_text: str,
        query_embedding: list[float],
        limit: int = 10,
        vector_weight: float = 0.7,
    ) -> list[SearchResult]:
        """
        Perform hybrid search combining vector similarity and keyword matching.

        Args:
            query_text: The text query for keyword matching
            query_embedding: The embedding vector for semantic search
            limit: Maximum number of results
            vector_weight: Weight for vector similarity (0-1), keyword weight is (1 - vector_weight)

        Returns:
            List of SearchResult objects
        """
        # LanceDB hybrid search with reranking
        try:
            results = (
                self._table.search(query_embedding, query_type="hybrid")
                .text(query_text)
                .limit(limit)
                .to_pandas()
            )
        except Exception:
            # Fall back to pure vector search if hybrid not available
            return self.search(query_embedding, limit=limit)

        search_results = []
        for _, row in results.iterrows():
            chunk = Chunk(
                id=row["id"],
                meeting_id=row["meeting_id"],
                meeting_title=row["meeting_title"],
                meeting_date=date.fromisoformat(row["meeting_date"]),
                speaker=_clean_value(row["speaker"]),
                speakers=_clean_value(row["speakers"], []),
                text=row["text"],
                start_time=row["start_time"],
                end_time=row["end_time"],
                chunk_index=row["chunk_index"],
                embedding=None,
            )
            search_results.append(SearchResult(chunk=chunk, score=row.get("_distance", 0.0)))

        return search_results
