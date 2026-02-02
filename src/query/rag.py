from __future__ import annotations

"""RAG (Retrieval-Augmented Generation) engine for meeting Q&A."""

from datetime import date
from typing import Any

from anthropic import Anthropic

from ..config import config
from ..db.sqlite_store import Meeting, MeetingStore
from ..db.vector_store import SearchResult
from .search import MeetingSearch


class RAGEngine:
    """
    RAG engine for answering natural language questions about meetings.

    Flow:
    1. Parse the question to extract intent and filters
    2. Search for relevant transcript chunks
    3. Build context from retrieved chunks
    4. Generate answer using Claude
    """

    DEFAULT_MODEL = "claude-sonnet-4-20250514"

    def __init__(
        self,
        search: MeetingSearch | None = None,
        meeting_store: MeetingStore | None = None,
        api_key: str | None = None,
        model: str = DEFAULT_MODEL,
    ):
        self._search = search
        self._meeting_store = meeting_store
        self.api_key = api_key or config.anthropic_api_key
        self.model = model

        if not self.api_key:
            raise ValueError("Anthropic API key is required for RAG")

        self._client = Anthropic(api_key=self.api_key)

    @property
    def search(self) -> MeetingSearch:
        if self._search is None:
            self._search = MeetingSearch()
        return self._search

    @property
    def meeting_store(self) -> MeetingStore:
        if self._meeting_store is None:
            self._meeting_store = MeetingStore()
        return self._meeting_store

    def ask(
        self,
        question: str,
        meeting_id: str | None = None,
        date_filter: str | None = None,
        participant: str | None = None,
        num_chunks: int = 10,
    ) -> dict[str, Any]:
        """
        Answer a question about meetings using RAG.

        Args:
            question: Natural language question
            meeting_id: Limit to a specific meeting
            date_filter: Natural language date filter (e.g., "this week")
            participant: Filter to content from a specific participant
            num_chunks: Number of transcript chunks to retrieve

        Returns:
            Dict with 'answer', 'sources', and 'chunks_used'
        """
        # Parse date filter if provided
        date_range = self.search._parse_date_filter(date_filter) if date_filter else (None, None)

        # Search with all filters combined
        results = self.search.search_transcripts(
            query=question,
            limit=num_chunks,
            meeting_id=meeting_id,
            date_range=date_range,
            speaker=participant,
        )

        if not results:
            return {
                "answer": "I couldn't find any relevant information in your meetings to answer this question.",
                "sources": [],
                "chunks_used": 0,
            }

        # Build context from chunks
        context = self._build_context(results)

        # Get meeting metadata for sources
        sources = self._get_sources(results)

        # Generate answer
        answer = self._generate_answer(question, context, sources)

        return {
            "answer": answer,
            "sources": sources,
            "chunks_used": len(results),
        }

    def summarize_period(
        self,
        date_filter: str,
        focus: str | None = None,
        participant: str | None = None,
    ) -> dict[str, Any]:
        """
        Generate a summary of meetings for a time period.

        Args:
            date_filter: Natural language date filter (e.g., "this week", "last month")
            focus: Optional focus area (e.g., "decisions", "action items", "projects")
            participant: Optional participant to filter meetings by

        Returns:
            Dict with 'summary', 'meetings_included', 'period'
        """
        # Parse date filter
        date_range = self.search._parse_date_filter(date_filter)

        # Get meetings in range, optionally filtered by participant
        meetings = self.search.search_meetings(
            start_date=date_range[0],
            end_date=date_range[1],
            participant=participant,
            limit=50,
        )

        if not meetings:
            msg = f"No meetings found for {date_filter}"
            if participant:
                msg += f" with {participant}"
            return {
                "summary": msg + ".",
                "meetings_included": 0,
                "period": date_filter,
            }

        # Build context from meeting summaries
        context_parts = []
        for meeting in meetings:
            part = f"**{meeting.title}** ({meeting.meeting_date})\n"
            if meeting.summary:
                part += f"{meeting.summary}\n"
            if meeting.action_items:
                part += "Action items:\n"
                for item in meeting.action_items:
                    part += f"  - {item.get('task', 'Unknown task')}"
                    if item.get("assigned_to"):
                        part += f" (assigned to {item['assigned_to']})"
                    part += "\n"
            context_parts.append(part)

        context = "\n---\n".join(context_parts)

        # Generate summary
        focus_instruction = ""
        if focus:
            focus_instruction = f"\nFocus particularly on: {focus}"

        prompt = f"""Based on the following meeting summaries from {date_filter}, provide a comprehensive digest.{focus_instruction}

Meeting Summaries:
{context}

Provide:
1. Overall summary of what happened (2-3 sentences)
2. Key decisions made
3. Important action items and their owners
4. Any notable themes or recurring topics

Format the response in markdown with clear sections."""

        response = self._client.messages.create(
            model=self.model,
            max_tokens=1000,
            messages=[{"role": "user", "content": prompt}],
        )

        return {
            "summary": response.content[0].text,
            "meetings_included": len(meetings),
            "period": date_filter,
        }

    def get_action_items(
        self,
        date_filter: str | None = None,
        assigned_to: str | None = None,
        pending_only: bool = True,
    ) -> list[dict[str, Any]]:
        """
        Get action items across meetings.

        Args:
            date_filter: Optional date filter
            assigned_to: Filter by assignee
            pending_only: Only return non-completed items

        Returns:
            List of action items with meeting context
        """
        completed = False if pending_only else None
        items = self.meeting_store.get_all_action_items(
            completed=completed,
            assigned_to=assigned_to,
        )

        # Apply date filter if specified
        if date_filter:
            date_range = self.search._parse_date_filter(date_filter)
            if date_range[0] or date_range[1]:
                filtered = []
                for item in items:
                    item_date = date.fromisoformat(item["meeting_date"])
                    if date_range[0] and item_date < date_range[0]:
                        continue
                    if date_range[1] and item_date > date_range[1]:
                        continue
                    filtered.append(item)
                items = filtered

        return items

    def _build_context(self, results: list[SearchResult]) -> str:
        """Build context string from search results."""
        parts = []
        for result in results:
            chunk = result.chunk
            part = f"[From: {chunk.meeting_title} | {chunk.meeting_date}]\n{chunk.text}"
            parts.append(part)

        return "\n\n---\n\n".join(parts)

    def _get_sources(self, results: list[SearchResult]) -> list[dict[str, Any]]:
        """Extract source information from results."""
        seen_meetings: set[str] = set()
        sources = []

        for result in results:
            if result.chunk.meeting_id not in seen_meetings:
                seen_meetings.add(result.chunk.meeting_id)
                sources.append({
                    "meeting_id": result.chunk.meeting_id,
                    "meeting_title": result.chunk.meeting_title,
                    "meeting_date": str(result.chunk.meeting_date),
                })

        return sources

    def _generate_answer(
        self,
        question: str,
        context: str,
        sources: list[dict[str, Any]],
    ) -> str:
        """Generate an answer using Claude."""
        source_list = "\n".join(
            f"- {s['meeting_title']} ({s['meeting_date']})" for s in sources
        )

        prompt = f"""Based on the following meeting transcript excerpts, answer the question.

Question: {question}

Relevant Meeting Excerpts:
{context}

Instructions:
- Answer the question directly and concisely based on the provided context
- If the context doesn't contain enough information to fully answer, say so
- Reference specific meetings when relevant
- Use bullet points for lists
- Be specific with names, dates, and decisions mentioned

Available sources:
{source_list}"""

        response = self._client.messages.create(
            model=self.model,
            max_tokens=1000,
            messages=[{"role": "user", "content": prompt}],
        )

        return response.content[0].text

    def find_decisions(
        self,
        topic: str | None = None,
        date_filter: str | None = None,
    ) -> dict[str, Any]:
        """
        Find decisions made in meetings.

        Args:
            topic: Optional topic to focus on
            date_filter: Optional date filter

        Returns:
            Dict with 'decisions' list and 'sources'
        """
        query = "decisions made agreed upon concluded"
        if topic:
            query = f"decision about {topic}"

        if date_filter:
            results = self.search.search_with_date_filter(query, date_filter, limit=15)
        else:
            results = self.search.search_transcripts(query, limit=15)

        if not results:
            return {"decisions": [], "sources": []}

        context = self._build_context(results)
        sources = self._get_sources(results)

        topic_focus = f" related to {topic}" if topic else ""

        prompt = f"""From the following meeting excerpts, extract any decisions that were made{topic_focus}.

Meeting Excerpts:
{context}

List each decision as a bullet point with:
- The decision itself
- Who made or approved it (if mentioned)
- Which meeting it was from

If no clear decisions were found, say so. Only include actual decisions, not discussions or pending items."""

        response = self._client.messages.create(
            model=self.model,
            max_tokens=800,
            messages=[{"role": "user", "content": prompt}],
        )

        return {
            "decisions": response.content[0].text,
            "sources": sources,
        }
