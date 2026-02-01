from __future__ import annotations

"""Recall.ai API client for meeting bot management and transcript retrieval."""

from datetime import datetime
from typing import Any

import httpx
from pydantic import BaseModel, Field

from .config import config


class Participant(BaseModel):
    """Meeting participant information."""

    id: int
    name: str
    is_host: bool = False
    platform: str | None = None


class Word(BaseModel):
    """A single word in the transcript with timing."""

    text: str
    start: float  # seconds from meeting start
    end: float


class Utterance(BaseModel):
    """A speaker's utterance (one or more words)."""

    speaker_name: str
    speaker_id: int | None = None
    words: list[Word]

    @property
    def text(self) -> str:
        """Get the full text of the utterance."""
        return " ".join(w.text for w in self.words)

    @property
    def start_time(self) -> float:
        """Get the start time of the utterance."""
        return self.words[0].start if self.words else 0.0

    @property
    def end_time(self) -> float:
        """Get the end time of the utterance."""
        return self.words[-1].end if self.words else 0.0


class Recording(BaseModel):
    """A bot's recording with media and transcript."""

    id: str
    video_url: str | None = None
    audio_url: str | None = None
    transcript_url: str | None = None


class BotStatusChange(BaseModel):
    """A status change event for a bot."""

    code: str
    sub_code: str | None = None
    created_at: datetime


class MeetingUrlInfo(BaseModel):
    """Meeting URL information from Recall.ai."""

    meeting_id: str | None = None
    platform: str | None = None
    url: str | None = None  # The actual URL if provided as string


class Bot(BaseModel):
    """A Recall.ai meeting bot."""

    id: str
    meeting_url_info: MeetingUrlInfo | None = None  # Parsed meeting URL info
    meeting_url: str | None = None  # Convenience field for URL string
    bot_name: str | None = None
    join_at: datetime | None = None
    status_changes: list[BotStatusChange] = Field(default_factory=list)
    recordings: list[Recording] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def current_status(self) -> str | None:
        """Get the most recent status."""
        if self.status_changes:
            return self.status_changes[-1].code
        return None

    @property
    def is_done(self) -> bool:
        """Check if the bot has completed."""
        return self.current_status == "done"

    @property
    def has_transcript(self) -> bool:
        """Check if the bot has a transcript available."""
        return any(r.transcript_url for r in self.recordings)


class RecallClient:
    """Client for interacting with the Recall.ai API."""

    def __init__(
        self,
        api_key: str | None = None,
        region: str | None = None,
        timeout: float = 30.0,
    ):
        self.api_key = api_key or config.recall_api_key
        self.region = region or config.recall_region
        self.base_url = f"https://{self.region}.recall.ai/api/v1"
        self.timeout = timeout

        if not self.api_key:
            raise ValueError("Recall API key is required")

        self._client = httpx.Client(
            base_url=self.base_url,
            headers={
                "Authorization": f"Token {self.api_key}",
                "Content-Type": "application/json",
            },
            timeout=timeout,
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self._client.close()

    def close(self):
        """Close the HTTP client."""
        self._client.close()

    def _request(self, method: str, path: str, **kwargs) -> dict[str, Any]:
        """Make an HTTP request to the Recall API."""
        response = self._client.request(method, path, **kwargs)
        response.raise_for_status()
        return response.json()

    def create_bot(
        self,
        meeting_url: str,
        bot_name: str = "Meeting Assistant",
        join_at: datetime | None = None,
        transcription_provider: str = "recallai_streaming",
        metadata: dict[str, Any] | None = None,
    ) -> Bot:
        """
        Create a bot to join a meeting.

        Args:
            meeting_url: The URL of the meeting to join
            bot_name: Display name for the bot in the meeting
            join_at: Schedule the bot to join at this time (None = join immediately)
            transcription_provider: Transcription provider to use
            metadata: Custom metadata to attach to the bot

        Returns:
            The created Bot object
        """
        payload: dict[str, Any] = {
            "meeting_url": meeting_url,
            "bot_name": bot_name,
            "recording_config": {
                "transcript": {
                    "provider": {transcription_provider: {}},
                },
            },
        }

        if join_at:
            payload["join_at"] = join_at.isoformat()

        if metadata:
            payload["metadata"] = metadata

        data = self._request("POST", "/bot", json=payload)
        return self._parse_bot(data)

    def get_bot(self, bot_id: str) -> Bot:
        """Get a bot by ID."""
        data = self._request("GET", f"/bot/{bot_id}")
        return self._parse_bot(data)

    def list_bots(
        self,
        status: str | None = None,
        created_after: datetime | None = None,
        limit: int = 100,
    ) -> list[Bot]:
        """
        List bots with optional filtering.

        Args:
            status: Filter by current status (e.g., "done", "in_call_recording")
            created_after: Only return bots created after this time
            limit: Maximum number of bots to return

        Returns:
            List of Bot objects
        """
        params: dict[str, Any] = {"limit": limit}

        if created_after:
            params["status_changes__gte"] = created_after.isoformat()

        data = self._request("GET", "/bot", params=params)
        bots = [self._parse_bot(b) for b in data.get("results", [])]

        # Filter by status if specified
        if status:
            bots = [b for b in bots if b.current_status == status]

        return bots

    def list_completed_bots(self, since: datetime | None = None) -> list[Bot]:
        """List all completed bots, optionally since a specific time."""
        return self.list_bots(status="done", created_after=since)

    def get_transcript(self, bot_id: str) -> list[Utterance]:
        """
        Get the transcript for a bot's recording.

        Args:
            bot_id: The bot ID to get the transcript for

        Returns:
            List of Utterance objects with speaker and word-level data
        """
        bot = self.get_bot(bot_id)

        transcript_url = None
        for recording in bot.recordings:
            if recording.transcript_url:
                transcript_url = recording.transcript_url
                break

        if not transcript_url:
            raise ValueError(f"No transcript available for bot {bot_id}")

        # Fetch the transcript from the download URL
        response = httpx.get(transcript_url, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()

        return [self._parse_utterance(u) for u in data]

    def delete_bot(self, bot_id: str) -> None:
        """Delete a bot and its recordings."""
        self._client.delete(f"/bot/{bot_id}")

    def _parse_bot(self, data: dict[str, Any]) -> Bot:
        """Parse raw API response into a Bot object."""
        recordings = []
        for rec in data.get("recordings", []):
            media = rec.get("media_shortcuts") or {}

            # Safely extract URLs with None checks at each level
            video_mixed = media.get("video_mixed") or {}
            audio_mixed = media.get("audio_mixed") or {}
            transcript = media.get("transcript") or {}

            video_data = video_mixed.get("data") or {}
            audio_data = audio_mixed.get("data") or {}
            transcript_data = transcript.get("data") or {}

            recordings.append(
                Recording(
                    id=rec["id"],
                    video_url=video_data.get("download_url"),
                    audio_url=audio_data.get("download_url"),
                    transcript_url=transcript_data.get("download_url"),
                )
            )

        status_changes = []
        for sc in data.get("status_changes", []):
            status_changes.append(
                BotStatusChange(
                    code=sc["code"],
                    sub_code=sc.get("sub_code"),
                    created_at=datetime.fromisoformat(sc["created_at"].replace("Z", "+00:00")),
                )
            )

        # Parse meeting_url which can be either a string or an object
        raw_meeting_url = data.get("meeting_url")
        meeting_url_str = None
        meeting_url_info = None

        if isinstance(raw_meeting_url, str):
            meeting_url_str = raw_meeting_url
            meeting_url_info = MeetingUrlInfo(url=raw_meeting_url)
        elif isinstance(raw_meeting_url, dict):
            meeting_url_info = MeetingUrlInfo(
                meeting_id=raw_meeting_url.get("meeting_id"),
                platform=raw_meeting_url.get("platform"),
            )
            # Construct URL from platform info if possible
            platform = raw_meeting_url.get("platform")
            meeting_id = raw_meeting_url.get("meeting_id")
            if platform == "google_meet" and meeting_id:
                meeting_url_str = f"https://meet.google.com/{meeting_id}"
            elif platform == "zoom" and meeting_id:
                meeting_url_str = f"https://zoom.us/j/{meeting_id}"

        return Bot(
            id=data["id"],
            meeting_url=meeting_url_str,
            meeting_url_info=meeting_url_info,
            bot_name=data.get("bot_name"),
            join_at=datetime.fromisoformat(data["join_at"].replace("Z", "+00:00"))
            if data.get("join_at")
            else None,
            status_changes=status_changes,
            recordings=recordings,
            metadata=data.get("metadata", {}),
        )

    def _parse_utterance(self, data: dict[str, Any]) -> Utterance:
        """Parse raw transcript utterance into an Utterance object.

        Handles the actual Recall.ai format:
        {
            "participant": {"id": 100, "name": "...", ...},
            "words": [
                {
                    "text": "...",
                    "start_timestamp": {"relative": 6.86, "absolute": "..."},
                    "end_timestamp": {"relative": 6.94, "absolute": "..."}
                }
            ]
        }
        """
        words = []
        for w in data.get("words", []):
            # Handle both formats: new format with nested timestamps and old format with flat times
            if "start_timestamp" in w:
                start = w["start_timestamp"].get("relative", 0.0)
                end = w["end_timestamp"].get("relative", 0.0)
            else:
                start = w.get("start", 0.0)
                end = w.get("end", 0.0)

            words.append(Word(text=w["text"], start=start, end=end))

        # Handle both formats: participant object or flat speaker fields
        if "participant" in data:
            participant = data["participant"]
            speaker_name = participant.get("name", "Unknown")
            speaker_id = participant.get("id")
        else:
            speaker_name = data.get("speaker_name", "Unknown")
            speaker_id = data.get("speaker_id")

        return Utterance(
            speaker_name=speaker_name,
            speaker_id=speaker_id,
            words=words,
        )
