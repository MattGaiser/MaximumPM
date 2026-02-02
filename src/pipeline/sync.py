from __future__ import annotations

"""Sync pipeline for fetching and processing meetings from Recall.ai."""

import json
import re
import uuid
from datetime import datetime, date
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from ..config import config
from ..logging_config import get_logger

logger = get_logger(__name__)
from ..db.sqlite_store import Meeting, MeetingStore
from ..db.transcript_store import TranscriptStore
from ..db.vector_store import VectorStore
from ..recall_client import Bot, RecallClient, Utterance
from .chunker import TranscriptChunker
from .embeddings import EmbeddingGenerator
from .enricher import MeetingEnricher

console = Console()


class SyncPipeline:
    """
    Orchestrates the sync process from Recall.ai to local storage.

    Flow:
    1. Fetch completed bots from Recall since last sync
    2. For each new bot:
       a. Download transcript
       b. Save raw transcript to disk
       c. Chunk transcript
       d. Generate embeddings
       e. Store in vector DB
       f. Enrich with summary/actions (optional)
       g. Save meeting metadata to SQLite
    3. Update last sync timestamp
    """

    def __init__(
        self,
        recall_client: RecallClient | None = None,
        meeting_store: MeetingStore | None = None,
        vector_store: VectorStore | None = None,
        transcript_store: TranscriptStore | None = None,
        embedding_generator: EmbeddingGenerator | None = None,
        enricher: MeetingEnricher | None = None,
        chunker: TranscriptChunker | None = None,
    ):
        # Initialize components (lazy load if not provided)
        self._recall_client = recall_client
        self._meeting_store = meeting_store
        self._vector_store = vector_store
        self._transcript_store = transcript_store
        self._embedding_generator = embedding_generator
        self._enricher = enricher
        self._chunker = chunker or TranscriptChunker()

    @property
    def recall_client(self) -> RecallClient:
        if self._recall_client is None:
            self._recall_client = RecallClient()
        return self._recall_client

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
    def transcript_store(self) -> TranscriptStore:
        if self._transcript_store is None:
            self._transcript_store = TranscriptStore()
        return self._transcript_store

    @property
    def embedding_generator(self) -> EmbeddingGenerator:
        if self._embedding_generator is None:
            self._embedding_generator = EmbeddingGenerator()
        return self._embedding_generator

    @property
    def enricher(self) -> MeetingEnricher | None:
        if self._enricher is None and config.anthropic_api_key:
            self._enricher = MeetingEnricher()
        return self._enricher

    def sync(
        self,
        since: datetime | None = None,
        enrich: bool = True,
        verbose: bool = True,
    ) -> dict[str, Any]:
        """
        Sync meetings from Recall.ai.

        Args:
            since: Only sync meetings after this time. If None, uses last sync time.
            enrich: Whether to generate summaries and extract action items
            verbose: Whether to print progress

        Returns:
            Dict with sync statistics
        """
        config.ensure_directories()

        # Determine sync start time
        if since is None:
            since = self.meeting_store.get_last_sync_time()

        if verbose:
            if since:
                console.print(f"[blue]Syncing meetings since {since.isoformat()}[/blue]")
            else:
                console.print("[blue]Syncing all completed meetings[/blue]")

        logger.info(f"Starting sync since={since.isoformat() if since else 'all'}")

        # Fetch completed bots
        bots = self.recall_client.list_completed_bots(since=since)
        logger.info(f"Found {len(bots)} completed bot(s) from Recall.ai")

        if verbose:
            console.print(f"[green]Found {len(bots)} completed meeting(s)[/green]")

        stats = {
            "total_found": len(bots),
            "synced": 0,
            "skipped": 0,
            "errors": 0,
            "error_details": [],
        }

        if not bots:
            return stats

        # Process each bot
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            disable=not verbose,
        ) as progress:
            task = progress.add_task("Processing meetings...", total=len(bots))

            for bot in bots:
                try:
                    # Check if already synced
                    existing = self.meeting_store.get_by_bot_id(bot.id)
                    if existing:
                        stats["skipped"] += 1
                        progress.advance(task)
                        continue

                    progress.update(task, description=f"Processing: {bot.bot_name or bot.id}")

                    # Process the meeting
                    self._process_bot(bot, enrich=enrich)
                    stats["synced"] += 1

                except Exception as e:
                    stats["errors"] += 1
                    stats["error_details"].append({"bot_id": bot.id, "error": str(e)})
                    logger.error(f"Failed to process bot {bot.id}: {e}", exc_info=True)
                    if verbose:
                        console.print(f"[red]Error processing {bot.id}: {e}[/red]")

                progress.advance(task)

        # Update last sync time
        self.meeting_store.set_last_sync_time(datetime.utcnow())

        if verbose:
            console.print(
                f"[green]Sync complete: {stats['synced']} synced, "
                f"{stats['skipped']} skipped, {stats['errors']} errors[/green]"
            )

        return stats

    def _process_bot(self, bot: Bot, enrich: bool = True) -> Meeting:
        """Process a single bot's meeting."""
        logger.debug(f"Processing bot {bot.id}: {bot.bot_name}")

        # Get transcript
        utterances = self.recall_client.get_transcript(bot.id)

        if not utterances:
            raise ValueError(f"No transcript available for bot {bot.id}")

        # Extract meeting info
        meeting_id = str(uuid.uuid4())
        meeting_title = self._extract_title(bot, utterances)
        platform = self._detect_platform(bot.meeting_url or "")
        participants = list(set(u.speaker_name for u in utterances))

        # Calculate duration
        duration_minutes = None
        if utterances:
            max_time = max(u.end_time for u in utterances)
            duration_minutes = int(max_time / 60)

        # Determine meeting date/time
        meeting_datetime = self._get_meeting_datetime(bot)
        meeting_date = meeting_datetime.date()

        # Save transcript with metadata
        transcript_metadata = {
            "title": meeting_title,
            "date": meeting_date,
            "start_time": meeting_datetime.isoformat(),
            "duration_minutes": duration_minutes,
            "platform": platform,
            "participants": participants,
        }
        transcript_path = self._save_transcript(meeting_id, utterances, transcript_metadata)

        # Chunk transcript
        chunks = self._chunker.chunk_transcript(
            utterances=utterances,
            meeting_id=meeting_id,
            meeting_title=meeting_title,
            meeting_date=meeting_date,
        )

        # Generate embeddings and store in vector DB
        if chunks:
            embedded_chunks = self.embedding_generator.embed_chunks(chunks)
            self.vector_store.add_chunks(embedded_chunks)

        # Enrich meeting data
        summary = None
        action_items: list[dict[str, Any]] = []
        topics: list[str] = []

        if enrich and self.enricher:
            try:
                logger.debug(f"Enriching meeting {meeting_id}")
                enrichment = self.enricher.enrich_meeting(
                    utterances=utterances,
                    meeting_title=meeting_title,
                    participants=participants,
                )
                summary = enrichment.get("summary")
                action_items = enrichment.get("action_items", [])
                topics = enrichment.get("topics", [])
                logger.info(f"Enriched meeting {meeting_id}: {len(action_items)} action items, {len(topics)} topics")
            except Exception as e:
                logger.warning(f"Enrichment failed for {meeting_id}: {e}", exc_info=True)
                console.print(f"[yellow]Warning: Enrichment failed: {e}[/yellow]")

        # Create and save meeting record
        meeting = Meeting(
            id=meeting_id,
            recall_bot_id=bot.id,
            title=meeting_title,
            meeting_date=meeting_date,
            start_time=meeting_datetime,
            duration_minutes=duration_minutes,
            platform=platform,
            meeting_url=bot.meeting_url,
            participants=participants,
            summary=summary,
            action_items=action_items,
            topics=topics,
            transcript_path=str(transcript_path),
        )

        self.meeting_store.save(meeting)
        logger.info(f"Saved meeting {meeting_id}: '{meeting_title}' with {len(participants)} participants")

        return meeting

    def _extract_title(self, bot: Bot, utterances: list[Utterance]) -> str:
        """Extract a meaningful title for the meeting."""
        # Use bot name if it looks like a meeting title
        if bot.bot_name and bot.bot_name != "Meeting Assistant":
            return bot.bot_name

        # Use metadata if available
        if bot.metadata.get("title"):
            return bot.metadata["title"]

        # Generate from participants and date
        participants = list(set(u.speaker_name for u in utterances))[:3]
        meeting_date = self._get_meeting_datetime(bot)

        if len(participants) == 2:
            return f"1:1 - {' & '.join(participants)}"
        elif participants:
            return f"Meeting with {', '.join(participants)}"
        else:
            return f"Meeting on {meeting_date.strftime('%B %d, %Y')}"

    def _detect_platform(self, meeting_url: str) -> str:
        """Detect the meeting platform from the URL."""
        url_lower = meeting_url.lower()

        if "zoom.us" in url_lower:
            return "zoom"
        elif "meet.google.com" in url_lower:
            return "google_meet"
        elif "teams.microsoft.com" in url_lower or "teams.live.com" in url_lower:
            return "teams"
        elif "webex" in url_lower:
            return "webex"
        elif "slack" in url_lower:
            return "slack"
        else:
            return "unknown"

    def _get_meeting_datetime(self, bot: Bot) -> datetime:
        """Get the meeting start datetime."""
        # Use join_at if available
        if bot.join_at:
            return bot.join_at

        # Use first status change as fallback
        if bot.status_changes:
            return bot.status_changes[0].created_at

        return datetime.utcnow()

    def _save_transcript(
        self,
        meeting_id: str,
        utterances: list[Utterance],
        metadata: dict[str, Any],
    ) -> Path:
        """Save transcript to organized storage with metadata."""
        # Convert utterances to serializable format
        data = [
            {
                "speaker_name": u.speaker_name,
                "speaker_id": u.speaker_id,
                "words": [{"text": w.text, "start": w.start, "end": w.end} for w in u.words],
            }
            for u in utterances
        ]

        # Use the organized transcript store
        return self.transcript_store.store_transcript(
            meeting_id=meeting_id,
            transcript_data=data,
            metadata=metadata,
        )

    def sync_single(self, bot_id: str, enrich: bool = True) -> Meeting:
        """Sync a single meeting by bot ID."""
        bot = self.recall_client.get_bot(bot_id)

        if not bot.is_done:
            raise ValueError(f"Bot {bot_id} is not complete (status: {bot.current_status})")

        return self._process_bot(bot, enrich=enrich)

    def resync_meeting(self, meeting_id: str, enrich: bool = True) -> Meeting:
        """Re-sync a meeting (useful for re-enrichment)."""
        meeting = self.meeting_store.get(meeting_id)
        if not meeting:
            raise ValueError(f"Meeting {meeting_id} not found")

        # Delete existing chunks
        self.vector_store.delete_meeting_chunks(meeting_id)

        # Get the bot and reprocess
        bot = self.recall_client.get_bot(meeting.recall_bot_id)
        return self._process_bot(bot, enrich=enrich)


def run_sync(since: datetime | None = None, enrich: bool = True) -> dict[str, Any]:
    """Convenience function to run sync from CLI."""
    pipeline = SyncPipeline()
    return pipeline.sync(since=since, enrich=enrich)
