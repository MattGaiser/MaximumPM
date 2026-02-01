"""
Organized transcript storage with date-based structure and participant indexing.

Storage structure:
    data/transcripts/
        index.json              # Quick lookup index
        2026/
            01/
                31/
                    {id}.json       # Raw transcript
                    {id}.meta.json  # Metadata sidecar
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from ..config import config


class TranscriptStore:
    """
    Manages organized transcript storage with indexing.
    """

    def __init__(self, base_path: Path | str | None = None):
        self.base_path = Path(base_path or config.transcripts_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
        self.index_path = self.base_path / "index.json"
        self._index: dict | None = None

    @property
    def index(self) -> dict:
        """Load or return cached index."""
        if self._index is None:
            self._index = self._load_index()
        return self._index

    def _load_index(self) -> dict:
        """Load index from disk."""
        if self.index_path.exists():
            try:
                return json.loads(self.index_path.read_text())
            except (json.JSONDecodeError, IOError):
                pass

        # Return empty index structure
        return {
            "meetings": {},
            "by_participant": {},
            "by_date": {},
            "version": 1,
        }

    def _save_index(self) -> None:
        """Save index to disk."""
        self.index_path.write_text(json.dumps(self.index, indent=2))

    def _get_date_path(self, meeting_date: date) -> Path:
        """Get the directory path for a given date."""
        return self.base_path / str(meeting_date.year) / f"{meeting_date.month:02d}" / f"{meeting_date.day:02d}"

    def _short_id(self, meeting_id: str) -> str:
        """Get shortened ID for filenames.

        For UUIDs like 'caf97e22-3580-4da5-a9f8-e64dbabf991a', returns 'caf97e22'.
        For other IDs, uses a hash-based approach to ensure uniqueness.
        """
        if "-" in meeting_id:
            parts = meeting_id.split("-")
            first_part = parts[0]
            # For standard UUIDs (first segment is 8 hex chars), use first part
            if len(first_part) == 8 and all(c in "0123456789abcdef" for c in first_part.lower()):
                return first_part
        # For non-UUID IDs, use hash to ensure uniqueness
        import hashlib
        return hashlib.md5(meeting_id.encode()).hexdigest()[:12]

    def store_transcript(
        self,
        meeting_id: str,
        transcript_data: list[dict],
        metadata: dict[str, Any],
    ) -> Path:
        """
        Store a transcript with metadata.

        Args:
            meeting_id: Unique meeting identifier
            transcript_data: Raw transcript data (list of utterances)
            metadata: Meeting metadata (title, date, participants, etc.)

        Returns:
            Path to the stored transcript
        """
        meeting_date = metadata.get("date")
        if isinstance(meeting_date, str):
            meeting_date = date.fromisoformat(meeting_date)
        elif isinstance(meeting_date, datetime):
            meeting_date = meeting_date.date()

        if not meeting_date:
            meeting_date = date.today()

        # Create date-based directory
        date_path = self._get_date_path(meeting_date)
        date_path.mkdir(parents=True, exist_ok=True)

        short_id = self._short_id(meeting_id)

        # Store transcript
        transcript_path = date_path / f"{short_id}.json"
        transcript_path.write_text(json.dumps(transcript_data, indent=2))

        # Extract participants from transcript if not provided
        participants = metadata.get("participants", [])
        if not participants and transcript_data:
            participants = list(set(
                u.get("speaker_name") or u.get("participant", {}).get("name", "Unknown")
                for u in transcript_data
            ))

        # Build metadata
        meta = {
            "id": meeting_id,
            "short_id": short_id,
            "title": metadata.get("title", "Untitled Meeting"),
            "date": str(meeting_date),
            "start_time": metadata.get("start_time"),
            "duration_minutes": metadata.get("duration_minutes"),
            "platform": metadata.get("platform"),
            "participants": participants,
            "word_count": sum(len(u.get("words", [])) for u in transcript_data),
            "utterance_count": len(transcript_data),
            "synced_at": datetime.now().isoformat(),
            "path": str(transcript_path.relative_to(self.base_path)),
        }

        # Store metadata sidecar
        meta_path = date_path / f"{short_id}.meta.json"
        meta_path.write_text(json.dumps(meta, indent=2))

        # Update index
        self._update_index(meeting_id, meta, participants, meeting_date)

        return transcript_path

    def _update_index(
        self,
        meeting_id: str,
        meta: dict,
        participants: list[str],
        meeting_date: date,
    ) -> None:
        """Update the index with new meeting."""
        date_str = str(meeting_date)

        # Add to meetings index
        self.index["meetings"][meeting_id] = {
            "title": meta["title"],
            "date": date_str,
            "path": meta["path"],
            "participants": participants,
            "duration_minutes": meta.get("duration_minutes"),
        }

        # Add to participant index
        for participant in participants:
            # Normalize participant name for indexing
            normalized = participant.strip()
            if normalized not in self.index["by_participant"]:
                self.index["by_participant"][normalized] = []
            if meeting_id not in self.index["by_participant"][normalized]:
                self.index["by_participant"][normalized].append(meeting_id)

        # Add to date index
        if date_str not in self.index["by_date"]:
            self.index["by_date"][date_str] = []
        if meeting_id not in self.index["by_date"][date_str]:
            self.index["by_date"][date_str].append(meeting_id)

        self._save_index()

    def get_transcript(self, meeting_id: str) -> list[dict] | None:
        """Get transcript data by meeting ID."""
        meeting_info = self.index["meetings"].get(meeting_id)
        if not meeting_info:
            # Try legacy flat storage
            legacy_path = self.base_path / f"{meeting_id}.json"
            if legacy_path.exists():
                return json.loads(legacy_path.read_text())
            return None

        transcript_path = self.base_path / meeting_info["path"]
        if transcript_path.exists():
            return json.loads(transcript_path.read_text())
        return None

    def get_metadata(self, meeting_id: str) -> dict | None:
        """Get meeting metadata."""
        meeting_info = self.index["meetings"].get(meeting_id)
        if not meeting_info:
            return None

        # Load full metadata from sidecar
        path = Path(meeting_info["path"])
        meta_path = self.base_path / path.parent / f"{path.stem}.meta.json"
        if meta_path.exists():
            return json.loads(meta_path.read_text())

        return meeting_info

    def find_by_participant(self, participant_name: str) -> list[str]:
        """
        Find all meeting IDs involving a participant.

        Args:
            participant_name: Full or partial participant name

        Returns:
            List of meeting IDs
        """
        results = []
        search_term = participant_name.lower()

        for name, meeting_ids in self.index["by_participant"].items():
            if search_term in name.lower():
                results.extend(meeting_ids)

        # Deduplicate while preserving order
        seen = set()
        unique_results = []
        for mid in results:
            if mid not in seen:
                seen.add(mid)
                unique_results.append(mid)

        return unique_results

    def find_by_date(self, meeting_date: date) -> list[str]:
        """Find all meeting IDs for a specific date."""
        return self.index["by_date"].get(str(meeting_date), [])

    def find_by_date_range(self, start_date: date, end_date: date) -> list[str]:
        """Find all meeting IDs within a date range."""
        results = []
        for date_str, meeting_ids in self.index["by_date"].items():
            d = date.fromisoformat(date_str)
            if start_date <= d <= end_date:
                results.extend(meeting_ids)
        return results

    def get_all_participants(self) -> dict[str, int]:
        """
        Get all participants and their meeting counts.

        Returns:
            Dict mapping participant name to meeting count
        """
        return {
            name: len(meetings)
            for name, meetings in self.index["by_participant"].items()
        }

    def get_participant_stats(self) -> list[dict]:
        """
        Get participant statistics sorted by meeting count.

        Returns:
            List of dicts with participant info
        """
        stats = []
        for name, meeting_ids in self.index["by_participant"].items():
            stats.append({
                "name": name,
                "meeting_count": len(meeting_ids),
                "meeting_ids": meeting_ids,
            })

        # Sort by meeting count descending
        stats.sort(key=lambda x: x["meeting_count"], reverse=True)
        return stats

    def search_meetings(
        self,
        participant: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        title_contains: str | None = None,
    ) -> list[dict]:
        """
        Search meetings with filters.

        Args:
            participant: Filter by participant name (partial match)
            start_date: Filter by start date
            end_date: Filter by end date
            title_contains: Filter by title substring

        Returns:
            List of meeting info dicts
        """
        # Start with all meetings or filtered by participant
        if participant:
            meeting_ids = set(self.find_by_participant(participant))
        else:
            meeting_ids = set(self.index["meetings"].keys())

        # Filter by date range
        if start_date or end_date:
            date_filtered = set()
            for date_str, ids in self.index["by_date"].items():
                d = date.fromisoformat(date_str)
                if start_date and d < start_date:
                    continue
                if end_date and d > end_date:
                    continue
                date_filtered.update(ids)
            meeting_ids &= date_filtered

        # Build results
        results = []
        for mid in meeting_ids:
            info = self.index["meetings"].get(mid)
            if not info:
                continue

            # Filter by title
            if title_contains and title_contains.lower() not in info["title"].lower():
                continue

            results.append({
                "id": mid,
                **info,
            })

        # Sort by date descending
        results.sort(key=lambda x: x["date"], reverse=True)
        return results

    def migrate_legacy_transcripts(self) -> int:
        """
        Migrate flat transcript files to organized structure.

        Returns:
            Number of transcripts migrated
        """
        migrated = 0

        # Find all .json files in the base directory (not in subdirectories)
        for json_file in self.base_path.glob("*.json"):
            # Skip index file
            if json_file.name == "index.json":
                continue

            # Skip if already in dated structure
            if json_file.name.endswith(".meta.json"):
                continue

            meeting_id = json_file.stem

            # Skip if already indexed
            if meeting_id in self.index["meetings"]:
                continue

            try:
                transcript_data = json.loads(json_file.read_text())

                # Try to determine date from transcript timestamps
                meeting_date = date.today()
                # Could extract from first utterance timestamp if available

                # Extract participants
                participants = list(set(
                    u.get("speaker_name") or u.get("participant", {}).get("name", "Unknown")
                    for u in transcript_data
                ))

                # Store in new structure
                self.store_transcript(
                    meeting_id=meeting_id,
                    transcript_data=transcript_data,
                    metadata={
                        "date": meeting_date,
                        "participants": participants,
                        "title": f"Meeting {meeting_id[:8]}",
                    }
                )

                # Optionally remove old file
                # json_file.unlink()

                migrated += 1

            except (json.JSONDecodeError, IOError) as e:
                print(f"Failed to migrate {json_file}: {e}")

        return migrated

    def transcript_exists(self, meeting_id: str) -> bool:
        """Check if a transcript exists for the given meeting ID."""
        if meeting_id in self.index["meetings"]:
            return True
        # Check legacy location
        legacy_path = self.base_path / f"{meeting_id}.json"
        return legacy_path.exists()
