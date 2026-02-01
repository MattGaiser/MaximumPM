from __future__ import annotations

"""Meeting enrichment using Claude for summaries and action items."""

from typing import Any

from anthropic import Anthropic

from ..config import config
from ..recall_client import Utterance


class MeetingEnricher:
    """
    Enriches meeting data using Claude for:
    - Summary generation
    - Action item extraction
    - Topic identification
    - Meeting classification
    """

    DEFAULT_MODEL = "claude-sonnet-4-20250514"

    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL):
        self.api_key = api_key or config.anthropic_api_key
        self.model = model

        if not self.api_key:
            raise ValueError("Anthropic API key is required for enrichment")

        self._client = Anthropic(api_key=self.api_key)

    def generate_summary(
        self,
        utterances: list[Utterance],
        meeting_title: str,
        max_bullets: int = 5,
    ) -> str:
        """
        Generate a concise bullet-point summary of the meeting.

        Args:
            utterances: The meeting transcript utterances
            meeting_title: Title of the meeting
            max_bullets: Maximum number of bullet points

        Returns:
            Markdown-formatted bullet-point summary
        """
        transcript_text = self._format_transcript(utterances)

        prompt = f"""Analyze this meeting transcript and provide a concise summary.

Meeting Title: {meeting_title}

Transcript:
{transcript_text}

Provide a summary with up to {max_bullets} bullet points covering:
- Key decisions made
- Important topics discussed
- Any notable outcomes or conclusions

Format as markdown bullet points. Be concise - each point should be 1-2 sentences max.
Do not include preamble, just output the bullet points."""

        response = self._client.messages.create(
            model=self.model,
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}],
        )

        return response.content[0].text

    def extract_action_items(
        self,
        utterances: list[Utterance],
        meeting_title: str,
        participants: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Extract action items from the meeting transcript.

        Args:
            utterances: The meeting transcript utterances
            meeting_title: Title of the meeting
            participants: List of participant names for assignee matching

        Returns:
            List of action items with 'task', 'assigned_to', 'due_date', 'completed' fields
        """
        transcript_text = self._format_transcript(utterances)

        participants_hint = ""
        if participants:
            participants_hint = f"\nParticipants in this meeting: {', '.join(participants)}"

        prompt = f"""Analyze this meeting transcript and extract action items.

Meeting Title: {meeting_title}{participants_hint}

Transcript:
{transcript_text}

Extract all action items, tasks, or follow-ups mentioned. For each item identify:
1. The task/action to be done
2. Who it's assigned to (if mentioned, otherwise "Unassigned")
3. Any deadline mentioned (if applicable, otherwise null)

Output as a JSON array with objects having these fields:
- "task": string describing the action item
- "assigned_to": string with assignee name or "Unassigned"
- "due_date": string in YYYY-MM-DD format or null
- "completed": false

Only output the JSON array, no other text. If no action items found, output an empty array []."""

        response = self._client.messages.create(
            model=self.model,
            max_tokens=1000,
            messages=[{"role": "user", "content": prompt}],
        )

        import json

        try:
            text = response.content[0].text.strip()
            # Handle potential markdown code blocks
            if text.startswith("```"):
                text = text.split("\n", 1)[1]
                text = text.rsplit("```", 1)[0]
            return json.loads(text)
        except json.JSONDecodeError:
            return []

    def identify_topics(
        self,
        utterances: list[Utterance],
        meeting_title: str,
        max_topics: int = 5,
    ) -> list[str]:
        """
        Identify main topics discussed in the meeting.

        Args:
            utterances: The meeting transcript utterances
            meeting_title: Title of the meeting
            max_topics: Maximum number of topics to return

        Returns:
            List of topic strings
        """
        transcript_text = self._format_transcript(utterances)

        prompt = f"""Analyze this meeting transcript and identify the main topics discussed.

Meeting Title: {meeting_title}

Transcript:
{transcript_text}

List up to {max_topics} main topics or themes discussed in this meeting.
Output as a JSON array of short topic strings (2-5 words each).
Only output the JSON array, no other text."""

        response = self._client.messages.create(
            model=self.model,
            max_tokens=200,
            messages=[{"role": "user", "content": prompt}],
        )

        import json

        try:
            text = response.content[0].text.strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[1]
                text = text.rsplit("```", 1)[0]
            return json.loads(text)
        except json.JSONDecodeError:
            return []

    def classify_meeting(
        self,
        utterances: list[Utterance],
        meeting_title: str,
        participants: list[str] | None = None,
    ) -> str:
        """
        Classify the meeting type.

        Returns one of: 'one_on_one', 'team_sync', 'customer_call',
        'executive_review', 'brainstorm', 'interview', 'other'
        """
        participant_count = len(set(u.speaker_name for u in utterances))
        transcript_sample = self._format_transcript(utterances[:20])  # First 20 utterances

        prompt = f"""Classify this meeting into one of these categories:
- one_on_one: 1:1 meeting between two people
- team_sync: Regular team standup or sync meeting
- customer_call: Meeting with external customers or clients
- executive_review: Meeting involving leadership review or decisions
- brainstorm: Creative ideation or planning session
- interview: Job interview or candidate discussion
- other: Doesn't fit the above categories

Meeting Title: {meeting_title}
Number of Participants: {participant_count}

Transcript Sample:
{transcript_sample}

Output only the category name, nothing else."""

        response = self._client.messages.create(
            model=self.model,
            max_tokens=50,
            messages=[{"role": "user", "content": prompt}],
        )

        classification = response.content[0].text.strip().lower()

        valid_types = [
            "one_on_one",
            "team_sync",
            "customer_call",
            "executive_review",
            "brainstorm",
            "interview",
            "other",
        ]
        return classification if classification in valid_types else "other"

    def enrich_meeting(
        self,
        utterances: list[Utterance],
        meeting_title: str,
        participants: list[str] | None = None,
    ) -> dict[str, Any]:
        """
        Perform full enrichment on a meeting.

        Returns dict with 'summary', 'action_items', 'topics', 'meeting_type'
        """
        return {
            "summary": self.generate_summary(utterances, meeting_title),
            "action_items": self.extract_action_items(utterances, meeting_title, participants),
            "topics": self.identify_topics(utterances, meeting_title),
            "meeting_type": self.classify_meeting(utterances, meeting_title, participants),
        }

    def _format_transcript(self, utterances: list[Utterance], max_chars: int = 15000) -> str:
        """Format utterances into readable transcript text, truncated if needed."""
        lines = []
        total_chars = 0

        for u in utterances:
            line = f"{u.speaker_name}: {u.text}"
            if total_chars + len(line) > max_chars:
                lines.append("\n[Transcript truncated...]")
                break
            lines.append(line)
            total_chars += len(line)

        return "\n".join(lines)
