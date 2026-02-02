"""SQLite storage for meeting metadata."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, date
from pathlib import Path
from typing import Any, Generator

from pydantic import BaseModel, Field

from ..config import config
from ..logging_config import get_logger

logger = get_logger(__name__)


class Meeting(BaseModel):
    """Meeting metadata stored in SQLite."""

    id: str  # UUID
    recall_bot_id: str
    title: str
    meeting_date: date
    start_time: datetime
    duration_minutes: int | None = None
    platform: str  # zoom, google_meet, teams
    meeting_url: str | None = None
    participants: list[str] = Field(default_factory=list)
    summary: str | None = None
    action_items: list[dict[str, Any]] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    transcript_path: str | None = None
    synced_at: datetime = Field(default_factory=datetime.utcnow)


class MeetingStore:
    """SQLite-based storage for meeting metadata."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or config.sqlite_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        """Get a database connection."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection, None, None]:
        """
        Context manager for atomic transactions.

        Usage:
            with store.transaction() as conn:
                store.save(meeting, conn=conn)
                store.update_summary(meeting_id, summary, conn=conn)
                # Automatically commits on success, rolls back on exception

        Yields:
            Active database connection within transaction
        """
        conn = self._get_connection()
        conn.execute("BEGIN IMMEDIATE")  # Lock for write
        try:
            yield conn
            conn.commit()
            logger.debug("Transaction committed successfully")
        except Exception as e:
            conn.rollback()
            logger.error(f"Transaction rolled back due to: {e}")
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        """Initialize the database schema."""
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS meetings (
                    id TEXT PRIMARY KEY,
                    recall_bot_id TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    meeting_date DATE NOT NULL,
                    start_time TIMESTAMP NOT NULL,
                    duration_minutes INTEGER,
                    platform TEXT NOT NULL,
                    meeting_url TEXT,
                    participants JSON NOT NULL DEFAULT '[]',
                    summary TEXT,
                    action_items JSON NOT NULL DEFAULT '[]',
                    topics JSON NOT NULL DEFAULT '[]',
                    transcript_path TEXT,
                    synced_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_meetings_date
                ON meetings(meeting_date)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_meetings_platform
                ON meetings(platform)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_meetings_synced_at
                ON meetings(synced_at)
            """)

            # Track sync state
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sync_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.commit()

    def save(self, meeting: Meeting, conn: sqlite3.Connection | None = None) -> None:
        """
        Save or update a meeting.

        Args:
            meeting: Meeting object to save
            conn: Optional connection for transaction support. If None, uses own connection.
        """
        should_close = conn is None
        if conn is None:
            conn = self._get_connection()

        try:
            conn.execute(
                """
                INSERT INTO meetings (
                    id, recall_bot_id, title, meeting_date, start_time,
                    duration_minutes, platform, meeting_url, participants,
                    summary, action_items, topics, transcript_path, synced_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    duration_minutes = excluded.duration_minutes,
                    participants = excluded.participants,
                    summary = excluded.summary,
                    action_items = excluded.action_items,
                    topics = excluded.topics,
                    transcript_path = excluded.transcript_path,
                    synced_at = excluded.synced_at
                """,
                (
                    meeting.id,
                    meeting.recall_bot_id,
                    meeting.title,
                    meeting.meeting_date.isoformat(),
                    meeting.start_time.isoformat(),
                    meeting.duration_minutes,
                    meeting.platform,
                    meeting.meeting_url,
                    json.dumps(meeting.participants),
                    meeting.summary,
                    json.dumps(meeting.action_items),
                    json.dumps(meeting.topics),
                    meeting.transcript_path,
                    meeting.synced_at.isoformat(),
                ),
            )
            if should_close:
                conn.commit()
        finally:
            if should_close:
                conn.close()

    def get(self, meeting_id: str) -> Meeting | None:
        """Get a meeting by ID."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM meetings WHERE id = ?", (meeting_id,)
            ).fetchone()

        if row:
            return self._row_to_meeting(row)
        return None

    def get_by_bot_id(self, recall_bot_id: str) -> Meeting | None:
        """Get a meeting by Recall bot ID."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM meetings WHERE recall_bot_id = ?", (recall_bot_id,)
            ).fetchone()

        if row:
            return self._row_to_meeting(row)
        return None

    def list(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
        platform: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Meeting]:
        """List meetings with optional filtering."""
        query = "SELECT * FROM meetings WHERE 1=1"
        params: list[Any] = []

        if start_date:
            query += " AND meeting_date >= ?"
            params.append(start_date.isoformat())

        if end_date:
            query += " AND meeting_date <= ?"
            params.append(end_date.isoformat())

        if platform:
            query += " AND platform = ?"
            params.append(platform)

        query += " ORDER BY start_time DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()

        return [self._row_to_meeting(row) for row in rows]

    def list_today(self) -> list[Meeting]:
        """List today's meetings."""
        today = date.today()
        return self.list(start_date=today, end_date=today)

    def list_recent(self, days: int = 7) -> list[Meeting]:
        """List meetings from the last N days."""
        from datetime import timedelta

        end = date.today()
        start = end - timedelta(days=days)
        return self.list(start_date=start, end_date=end)

    def search_by_title(self, query: str, limit: int = 20) -> list[Meeting]:
        """Search meetings by title (case-insensitive)."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM meetings
                WHERE title LIKE ?
                ORDER BY start_time DESC
                LIMIT ?
                """,
                (f"%{query}%", limit),
            ).fetchall()

        return [self._row_to_meeting(row) for row in rows]

    def get_all_action_items(
        self, completed: bool | None = None, assigned_to: str | None = None
    ) -> list[dict[str, Any]]:
        """Get all action items across meetings."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT id, title, meeting_date, action_items FROM meetings WHERE action_items != '[]'"
            ).fetchall()

        all_items = []
        for row in rows:
            items = json.loads(row["action_items"])
            for item in items:
                item["meeting_id"] = row["id"]
                item["meeting_title"] = row["title"]
                item["meeting_date"] = row["meeting_date"]

                # Filter by completed status
                if completed is not None and item.get("completed", False) != completed:
                    continue

                # Filter by assignee
                if assigned_to and item.get("assigned_to", "").lower() != assigned_to.lower():
                    continue

                all_items.append(item)

        return all_items

    def update_summary(self, meeting_id: str, summary: str) -> None:
        """Update a meeting's summary."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE meetings SET summary = ? WHERE id = ?",
                (summary, meeting_id),
            )
            conn.commit()

    def update_action_items(self, meeting_id: str, action_items: list[dict[str, Any]]) -> None:
        """Update a meeting's action items."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE meetings SET action_items = ? WHERE id = ?",
                (json.dumps(action_items), meeting_id),
            )
            conn.commit()

    def update_topics(self, meeting_id: str, topics: list[str]) -> None:
        """Update a meeting's topics."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE meetings SET topics = ? WHERE id = ?",
                (json.dumps(topics), meeting_id),
            )
            conn.commit()

    def delete(self, meeting_id: str) -> bool:
        """Delete a meeting. Returns True if deleted."""
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))
            conn.commit()
            return cursor.rowcount > 0

    def get_sync_state(self, key: str) -> str | None:
        """Get a sync state value."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT value FROM sync_state WHERE key = ?", (key,)
            ).fetchone()
        return row["value"] if row else None

    def set_sync_state(self, key: str, value: str) -> None:
        """Set a sync state value."""
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO sync_state (key, value, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (key, value),
            )
            conn.commit()

    def get_last_sync_time(self) -> datetime | None:
        """Get the last successful sync time."""
        value = self.get_sync_state("last_sync_time")
        if value:
            return datetime.fromisoformat(value)
        return None

    def set_last_sync_time(self, timestamp: datetime) -> None:
        """Set the last successful sync time."""
        self.set_sync_state("last_sync_time", timestamp.isoformat())

    def _row_to_meeting(self, row: sqlite3.Row) -> Meeting:
        """Convert a database row to a Meeting object."""
        return Meeting(
            id=row["id"],
            recall_bot_id=row["recall_bot_id"],
            title=row["title"],
            meeting_date=date.fromisoformat(row["meeting_date"]),
            start_time=datetime.fromisoformat(row["start_time"]),
            duration_minutes=row["duration_minutes"],
            platform=row["platform"],
            meeting_url=row["meeting_url"],
            participants=json.loads(row["participants"]),
            summary=row["summary"],
            action_items=json.loads(row["action_items"]),
            topics=json.loads(row["topics"]),
            transcript_path=row["transcript_path"],
            synced_at=datetime.fromisoformat(row["synced_at"]),
        )

    def stats(self) -> dict[str, Any]:
        """Get database statistics."""
        with self._get_connection() as conn:
            total = conn.execute("SELECT COUNT(*) as count FROM meetings").fetchone()["count"]
            by_platform = conn.execute(
                "SELECT platform, COUNT(*) as count FROM meetings GROUP BY platform"
            ).fetchall()
            recent = conn.execute(
                "SELECT COUNT(*) as count FROM meetings WHERE meeting_date >= date('now', '-7 days')"
            ).fetchone()["count"]

        return {
            "total_meetings": total,
            "meetings_last_7_days": recent,
            "by_platform": {row["platform"]: row["count"] for row in by_platform},
        }
