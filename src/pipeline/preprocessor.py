"""Transcript preprocessing to convert raw word-level data into readable text."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..recall_client import Utterance, Word


# Common contractions to fix (word followed by 've, 'll, 't, etc.)
CONTRACTION_SUFFIXES = {"'ve", "'ll", "'re", "'m", "'d", "'s", "'t", "n't"}

# Pause threshold for adding punctuation (seconds)
SENTENCE_PAUSE_THRESHOLD = 1.2  # Likely end of sentence
CLAUSE_PAUSE_THRESHOLD = 1.0   # Likely comma (increased to reduce false positives)


@dataclass
class ProcessedUtterance:
    """A preprocessed utterance with cleaned text."""
    speaker_name: str
    speaker_id: int | None
    text: str
    start_time: float
    end_time: float


def preprocess_transcript(utterances: list[Utterance]) -> list[ProcessedUtterance]:
    """
    Preprocess utterances to create readable, meaningful text.

    Transformations:
    - Joins words into flowing sentences
    - Fixes contractions (i 've → I've)
    - Adds punctuation based on pauses
    - Capitalizes I, sentence starts, and common proper nouns
    - Removes redundant whitespace
    """
    processed = []

    for utterance in utterances:
        if not utterance.words:
            continue

        text = _process_words(utterance.words)

        processed.append(ProcessedUtterance(
            speaker_name=utterance.speaker_name,
            speaker_id=utterance.speaker_id,
            text=text,
            start_time=utterance.start_time,
            end_time=utterance.end_time,
        ))

    return processed


def _process_words(words: list[Word]) -> str:
    """Process a list of words into readable text."""
    if not words:
        return ""

    parts = []

    for i, word in enumerate(words):
        text = word.text

        # Check for contraction suffix that should be joined
        if text in CONTRACTION_SUFFIXES or text.startswith("'"):
            # Join with previous word (no space)
            if parts:
                parts[-1] = parts[-1] + text
                continue

        # Check for pause before this word (add punctuation)
        if i > 0:
            gap = word.start - words[i-1].end

            if gap >= SENTENCE_PAUSE_THRESHOLD:
                # End of sentence - add period to previous word
                if parts and not parts[-1].endswith(('.', '?', '!')):
                    parts[-1] = parts[-1] + '.'
            elif gap >= CLAUSE_PAUSE_THRESHOLD:
                # Clause break - add comma
                if parts and not parts[-1].endswith((',', '.', '?', '!', ':')):
                    parts[-1] = parts[-1] + ','

        parts.append(text)

    # Join and clean up
    text = ' '.join(parts)

    # Fix common issues
    text = _fix_capitalization(text)
    text = _fix_spacing(text)

    # Ensure ends with punctuation
    if text and not text[-1] in '.?!':
        text += '.'

    return text


def _fix_capitalization(text: str) -> str:
    """Fix capitalization: I, sentence starts, etc."""

    # Capitalize standalone "i"
    text = re.sub(r'\bi\b', 'I', text)

    # Capitalize after sentence-ending punctuation
    text = re.sub(r'([.!?]\s+)([a-z])', lambda m: m.group(1) + m.group(2).upper(), text)

    # Capitalize first character
    if text and text[0].islower():
        text = text[0].upper() + text[1:]

    return text


def _fix_spacing(text: str) -> str:
    """Fix spacing issues."""

    # Remove space before punctuation
    text = re.sub(r'\s+([.,!?;:])', r'\1', text)

    # Ensure space after punctuation
    text = re.sub(r'([.,!?;:])([A-Za-z])', r'\1 \2', text)

    # Remove multiple spaces
    text = re.sub(r'\s+', ' ', text)

    # Fix contractions that got spaced out
    text = re.sub(r"(\w)\s+'(\w)", r"\1'\2", text)

    return text.strip()


def preprocess_utterance_text(utterance: Utterance) -> str:
    """
    Convenience function to preprocess a single utterance's text.

    Use this when you just need the cleaned text without creating
    a full ProcessedUtterance object.
    """
    if not utterance.words:
        return ""
    return _process_words(utterance.words)
