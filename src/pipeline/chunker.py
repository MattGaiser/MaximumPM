from __future__ import annotations

"""Transcript chunking for optimal RAG retrieval."""

from datetime import date

from ..db.vector_store import Chunk
from ..recall_client import Utterance
from .preprocessor import preprocess_utterance_text


class TranscriptChunker:
    """
    Chunks transcripts into segments suitable for embedding and retrieval.

    Strategy:
    - Chunks by time windows (default 5 minutes)
    - Preserves speaker attribution
    - Adds overlap between chunks for context continuity
    - Includes meeting metadata in each chunk for context
    """

    def __init__(
        self,
        window_seconds: int = 300,  # 5 minutes
        overlap_seconds: int = 60,  # 1 minute overlap
        min_chunk_words: int = 50,  # Minimum words per chunk
        max_chunk_words: int = 1000,  # Maximum words per chunk
    ):
        self.window_seconds = window_seconds
        # Ensure overlap is less than window to prevent infinite loops
        self.overlap_seconds = min(overlap_seconds, window_seconds - 1) if window_seconds > 1 else 0
        self.min_chunk_words = min_chunk_words
        self.max_chunk_words = max_chunk_words

    def chunk_transcript(
        self,
        utterances: list[Utterance],
        meeting_id: str,
        meeting_title: str,
        meeting_date: date,
    ) -> list[Chunk]:
        """
        Chunk a transcript into segments for embedding.

        Args:
            utterances: List of utterances from the transcript
            meeting_id: ID of the meeting
            meeting_title: Title of the meeting
            meeting_date: Date of the meeting

        Returns:
            List of Chunk objects ready for embedding
        """
        if not utterances:
            return []

        # Get total duration
        max_time = max(u.end_time for u in utterances)
        chunks = []
        chunk_index = 0

        # Calculate window boundaries with overlap
        current_start = 0.0
        while current_start < max_time:
            current_end = current_start + self.window_seconds

            # Get utterances in this window
            window_utterances = [
                u for u in utterances
                if u.start_time < current_end and u.end_time > current_start
            ]

            if window_utterances:
                # Build chunk text with speaker labels
                chunk_text = self._format_chunk_text(
                    window_utterances, meeting_title, meeting_date, current_start, current_end
                )

                # Get speakers in this chunk
                speakers = list(set(u.speaker_name for u in window_utterances))
                primary_speaker = self._get_primary_speaker(window_utterances)

                # Check word count
                word_count = len(chunk_text.split())

                if word_count >= self.min_chunk_words:
                    chunks.append(
                        Chunk(
                            id=f"{meeting_id}_{chunk_index}",
                            meeting_id=meeting_id,
                            meeting_title=meeting_title,
                            meeting_date=meeting_date,
                            speaker=primary_speaker,
                            speakers=speakers,
                            text=chunk_text,
                            start_time=current_start,
                            end_time=min(current_end, max_time),
                            chunk_index=chunk_index,
                        )
                    )
                    chunk_index += 1

            # Move to next window (with overlap)
            current_start += self.window_seconds - self.overlap_seconds

        # Handle case where we have utterances but no chunks met minimum
        if not chunks and utterances:
            # Create a single chunk with all content
            chunk_text = self._format_chunk_text(
                utterances, meeting_title, meeting_date, 0, max_time
            )
            speakers = list(set(u.speaker_name for u in utterances))

            chunks.append(
                Chunk(
                    id=f"{meeting_id}_0",
                    meeting_id=meeting_id,
                    meeting_title=meeting_title,
                    meeting_date=meeting_date,
                    speaker=self._get_primary_speaker(utterances),
                    speakers=speakers,
                    text=chunk_text,
                    start_time=0,
                    end_time=max_time,
                    chunk_index=0,
                )
            )

        return chunks

    def _format_chunk_text(
        self,
        utterances: list[Utterance],
        meeting_title: str,
        meeting_date: date,
        start_time: float,
        end_time: float,
    ) -> str:
        """Format utterances into chunk text with context header."""
        # Header with meeting context
        start_str = self._format_time(start_time)
        end_str = self._format_time(end_time)
        header = f"[Meeting: {meeting_title} | {meeting_date} | {start_str}-{end_str}]\n\n"

        # Format utterances with speaker labels
        lines = []
        current_speaker = None

        for utterance in sorted(utterances, key=lambda u: u.start_time):
            if utterance.speaker_name != current_speaker:
                current_speaker = utterance.speaker_name
                lines.append(f"\n{current_speaker}:")

            # Preprocess the utterance text for readability
            processed_text = preprocess_utterance_text(utterance)
            lines.append(f"  {processed_text}")

        return header + "\n".join(lines).strip()

    def _format_time(self, seconds: float) -> str:
        """Format seconds as HH:MM:SS."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    def _get_primary_speaker(self, utterances: list[Utterance]) -> str | None:
        """Get the speaker with the most words in the utterances."""
        if not utterances:
            return None

        speaker_words: dict[str, int] = {}
        for u in utterances:
            word_count = len(u.words)
            speaker_words[u.speaker_name] = speaker_words.get(u.speaker_name, 0) + word_count

        if not speaker_words:
            return None

        return max(speaker_words, key=speaker_words.get)  # type: ignore

    def chunk_by_speaker_turns(
        self,
        utterances: list[Utterance],
        meeting_id: str,
        meeting_title: str,
        meeting_date: date,
        max_turns_per_chunk: int = 10,
    ) -> list[Chunk]:
        """
        Alternative chunking strategy: chunk by speaker turns.

        This groups consecutive utterances by speaker changes,
        which can be better for conversational analysis.
        """
        if not utterances:
            return []

        chunks = []
        current_turns: list[Utterance] = []
        turn_count = 0
        chunk_index = 0

        for i, utterance in enumerate(utterances):
            # Check if speaker changed
            is_new_speaker = (
                not current_turns or current_turns[-1].speaker_name != utterance.speaker_name
            )

            if is_new_speaker:
                turn_count += 1

            current_turns.append(utterance)

            # Create chunk when we hit max turns or end
            if turn_count >= max_turns_per_chunk or i == len(utterances) - 1:
                if current_turns:
                    chunk_text = self._format_chunk_text(
                        current_turns,
                        meeting_title,
                        meeting_date,
                        current_turns[0].start_time,
                        current_turns[-1].end_time,
                    )
                    speakers = list(set(u.speaker_name for u in current_turns))

                    chunks.append(
                        Chunk(
                            id=f"{meeting_id}_{chunk_index}",
                            meeting_id=meeting_id,
                            meeting_title=meeting_title,
                            meeting_date=meeting_date,
                            speaker=self._get_primary_speaker(current_turns),
                            speakers=speakers,
                            text=chunk_text,
                            start_time=current_turns[0].start_time,
                            end_time=current_turns[-1].end_time,
                            chunk_index=chunk_index,
                        )
                    )
                    chunk_index += 1

                # Keep last turn for overlap
                if current_turns and i < len(utterances) - 1:
                    # Find last speaker's utterances
                    last_speaker = current_turns[-1].speaker_name
                    overlap = [u for u in current_turns if u.speaker_name == last_speaker][-2:]
                    current_turns = overlap
                    turn_count = 1 if overlap else 0
                else:
                    current_turns = []
                    turn_count = 0

        return chunks
