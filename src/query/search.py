from __future__ import annotations

"""Search functionality for meetings and transcripts."""

import re
from datetime import date, datetime, timedelta
from typing import Any

from ..db.sqlite_store import Meeting, MeetingStore
from ..db.transcript_store import TranscriptStore
from ..db.vector_store import Chunk, SearchResult, VectorStore
from ..pipeline.embeddings import EmbeddingGenerator


class MeetingSearch:
    """
    Search interface for meetings and transcript content.

    Supports:
    - Semantic search across transcript chunks
    - Keyword search in meeting titles
    - Date-based filtering with natural language parsing
    - Participant filtering
    """

    def __init__(
        self,
        meeting_store: MeetingStore | None = None,
        vector_store: VectorStore | None = None,
        transcript_store: TranscriptStore | None = None,
        embedding_generator: EmbeddingGenerator | None = None,
    ):
        self._meeting_store = meeting_store
        self._vector_store = vector_store
        self._transcript_store = transcript_store
        self._embedding_generator = embedding_generator

    @property
    def meeting_store(self) -> MeetingStore:
        if self._meeting_store is None:
            self._meeting_store = MeetingStore()
        return self._meeting_store

    @property
    def vector_store(self) -> VectorStore:
        if self._vector_store is None:
            self._vector_store = VectorStore()
        return self._vector_store

    @property
    def embedding_generator(self) -> EmbeddingGenerator:
        if self._embedding_generator is None:
            self._embedding_generator = EmbeddingGenerator()
        return self._embedding_generator

    @property
    def transcript_store(self) -> TranscriptStore:
        if self._transcript_store is None:
            self._transcript_store = TranscriptStore()
        return self._transcript_store

    def search_transcripts(
        self,
        query: str,
        limit: int = 10,
        meeting_id: str | None = None,
        date_range: tuple[date | None, date | None] | None = None,
        speaker: str | None = None,
    ) -> list[SearchResult]:
        """
        Search transcript chunks using semantic similarity.

        Args:
            query: Natural language search query
            limit: Maximum number of results
            meeting_id: Filter to a specific meeting
            date_range: Tuple of (start_date, end_date) for filtering
            speaker: Filter to chunks with this speaker

        Returns:
            List of SearchResult objects with chunks and scores
        """
        # Generate query embedding
        query_embedding = self.embedding_generator.embed_query(query)

        # Parse date range
        start_date, end_date = date_range if date_range else (None, None)

        # Search vector store
        results = self.vector_store.search(
            query_embedding=query_embedding,
            limit=limit,
            meeting_id=meeting_id,
            start_date=start_date,
            end_date=end_date,
            speaker=speaker,
        )

        return results

    def search_with_date_filter(
        self,
        query: str,
        date_filter: str,
        limit: int = 10,
    ) -> list[SearchResult]:
        """
        Search with natural language date filter.

        Args:
            query: Search query
            date_filter: Natural language date like "today", "this week", "last month"
            limit: Maximum number of results

        Returns:
            List of SearchResult objects
        """
        date_range = self._parse_date_filter(date_filter)
        return self.search_transcripts(query, limit=limit, date_range=date_range)

    def search_meetings(
        self,
        query: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        platform: str | None = None,
        participant: str | None = None,
        limit: int = 20,
    ) -> list[Meeting]:
        """
        Search meeting metadata.

        Args:
            query: Text to search in meeting titles
            start_date: Filter meetings on or after this date
            end_date: Filter meetings on or before this date
            platform: Filter by platform (zoom, google_meet, teams)
            participant: Filter by participant name (partial match)
            limit: Maximum number of results

        Returns:
            List of Meeting objects
        """
        # If filtering by participant, get meeting IDs from transcript store
        participant_meeting_ids: set[str] | None = None
        if participant:
            participant_meeting_ids = set(self.transcript_store.find_by_participant(participant))

        if query:
            # Search by title first, then apply other filters
            meetings = self.meeting_store.search_by_title(query, limit=limit * 2)

            # Apply additional filters
            if start_date:
                meetings = [m for m in meetings if m.meeting_date >= start_date]
            if end_date:
                meetings = [m for m in meetings if m.meeting_date <= end_date]
            if platform:
                meetings = [m for m in meetings if m.platform == platform]
            if participant_meeting_ids is not None:
                meetings = [m for m in meetings if m.id in participant_meeting_ids]

            return meetings[:limit]
        else:
            meetings = self.meeting_store.list(
                start_date=start_date,
                end_date=end_date,
                platform=platform,
                limit=limit * 2 if participant else limit,
            )

            # Apply participant filter
            if participant_meeting_ids is not None:
                meetings = [m for m in meetings if m.id in participant_meeting_ids]

            return meetings[:limit]

    def get_meeting_context(
        self,
        meeting_id: str,
        include_chunks: bool = True,
    ) -> dict[str, Any]:
        """
        Get full context for a meeting.

        Returns meeting metadata and optionally all transcript chunks.
        """
        meeting = self.meeting_store.get(meeting_id)
        if not meeting:
            raise ValueError(f"Meeting {meeting_id} not found")

        result: dict[str, Any] = {"meeting": meeting}

        if include_chunks:
            chunks = self.vector_store.get_chunks_for_meeting(meeting_id)
            result["chunks"] = chunks

        return result

    def find_similar_discussions(
        self,
        text: str,
        exclude_meeting_id: str | None = None,
        limit: int = 5,
    ) -> list[SearchResult]:
        """
        Find similar discussions across all meetings.

        Useful for finding related topics discussed in other meetings.
        """
        results = self.search_transcripts(text, limit=limit * 2)

        # Exclude specified meeting
        if exclude_meeting_id:
            results = [r for r in results if r.chunk.meeting_id != exclude_meeting_id]

        return results[:limit]

    def search_by_participant(
        self,
        participant_name: str,
        query: str | None = None,
        limit: int = 10,
    ) -> list[SearchResult]:
        """
        Search for content from a specific participant.

        Args:
            participant_name: Name of the participant (case-insensitive partial match)
            query: Optional search query to filter results
            limit: Maximum number of results
        """
        if query:
            # Semantic search with speaker filter
            return self.search_transcripts(
                query=query,
                limit=limit,
                speaker=participant_name,
            )
        else:
            # Just get chunks from this speaker
            # This is a workaround since vector store requires a query
            # We'll search for a generic query and filter
            all_results = self.search_transcripts(
                query="meeting discussion",
                limit=limit * 5,
                speaker=participant_name,
            )
            return all_results[:limit]

    def list_participants(self, limit: int | None = None) -> list[dict]:
        """
        List all participants with their meeting counts.

        Args:
            limit: Maximum number of participants to return (sorted by meeting count)

        Returns:
            List of dicts with 'name' and 'meeting_count' keys
        """
        stats = self.transcript_store.get_participant_stats()
        if limit:
            stats = stats[:limit]
        return stats

    def get_meetings_with_participant(
        self,
        participant_name: str,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 20,
    ) -> list[Meeting]:
        """
        Get all meetings involving a participant.

        Args:
            participant_name: Name of the participant (partial match)
            start_date: Filter by start date
            end_date: Filter by end date
            limit: Maximum number of results

        Returns:
            List of Meeting objects
        """
        return self.search_meetings(
            participant=participant_name,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )

    def _parse_date_filter(self, filter_text: str) -> tuple[date | None, date | None]:
        """
        Parse natural language date filter into date range.

        Supports:
        - today, yesterday
        - this week, last week
        - this month, last month
        - last N days
        - YYYY-MM-DD format
        """
        filter_lower = filter_text.lower().strip()
        today = date.today()

        if filter_lower == "today":
            return (today, today)

        elif filter_lower == "yesterday":
            yesterday = today - timedelta(days=1)
            return (yesterday, yesterday)

        elif filter_lower == "this week":
            # Start of week (Monday)
            start = today - timedelta(days=today.weekday())
            return (start, today)

        elif filter_lower == "last week":
            # Previous week Monday to Sunday
            start = today - timedelta(days=today.weekday() + 7)
            end = start + timedelta(days=6)
            return (start, end)

        elif filter_lower == "this month":
            start = today.replace(day=1)
            return (start, today)

        elif filter_lower == "last month":
            # First day of last month
            first_of_this_month = today.replace(day=1)
            last_of_last_month = first_of_this_month - timedelta(days=1)
            first_of_last_month = last_of_last_month.replace(day=1)
            return (first_of_last_month, last_of_last_month)

        elif match := re.match(r"last (\d+) days?", filter_lower):
            days = int(match.group(1))
            start = today - timedelta(days=days)
            return (start, today)

        elif match := re.match(r"(\d{4})-(\d{2})-(\d{2})", filter_lower):
            # Specific date
            specific_date = date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
            return (specific_date, specific_date)

        else:
            # Try to parse as a month name
            month_names = {
                "january": 1, "february": 2, "march": 3, "april": 4,
                "may": 5, "june": 6, "july": 7, "august": 8,
                "september": 9, "october": 10, "november": 11, "december": 12,
                "jan": 1, "feb": 2, "mar": 3, "apr": 4,
                "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
            }

            for name, month in month_names.items():
                if name in filter_lower:
                    # Assume current year unless month is in the future
                    year = today.year
                    if month > today.month:
                        year -= 1

                    start = date(year, month, 1)
                    # Last day of month
                    if month == 12:
                        end = date(year + 1, 1, 1) - timedelta(days=1)
                    else:
                        end = date(year, month + 1, 1) - timedelta(days=1)

                    return (start, end)

            # No match, return no filter
            return (None, None)
