from __future__ import annotations

"""Embedding generation for transcript chunks."""

import time
import logging

from openai import OpenAI, RateLimitError, APIError, APIConnectionError

from ..config import config
from ..db.vector_store import Chunk
from ..exceptions import EmbeddingError, APIKeyMissingError

logger = logging.getLogger(__name__)


class EmbeddingGenerator:
    """
    Generates embeddings for transcript chunks using OpenAI.

    Uses text-embedding-3-small by default for good quality at low cost.
    """

    DEFAULT_MODEL = "text-embedding-3-small"
    EMBEDDING_DIM = 1536

    def __init__(
        self,
        api_key: str | None = None,
        model: str = DEFAULT_MODEL,
        batch_size: int = 100,
        max_retries: int = 3,
        retry_delay: float = 1.0,
    ):
        self.api_key = api_key or config.openai_api_key
        self.model = model
        self.batch_size = batch_size
        self.max_retries = max_retries
        self.retry_delay = retry_delay

        if not self.api_key:
            raise APIKeyMissingError("OPENAI_API_KEY")

        self._client = OpenAI(api_key=self.api_key)

    def _call_with_retry(self, func, *args, **kwargs):
        """Execute a function with retry logic for transient errors."""
        last_error = None
        for attempt in range(self.max_retries):
            try:
                return func(*args, **kwargs)
            except RateLimitError as e:
                last_error = e
                wait_time = self.retry_delay * (2 ** attempt)  # Exponential backoff
                logger.warning(f"Rate limited, waiting {wait_time}s before retry {attempt + 1}/{self.max_retries}")
                time.sleep(wait_time)
            except APIConnectionError as e:
                last_error = e
                if attempt < self.max_retries - 1:
                    wait_time = self.retry_delay
                    logger.warning(f"Connection error, retrying in {wait_time}s: {e}")
                    time.sleep(wait_time)
            except APIError as e:
                # Non-retryable API errors
                raise EmbeddingError(f"OpenAI API error: {e}") from e

        raise EmbeddingError(f"Failed after {self.max_retries} retries: {last_error}")

    def embed_text(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        if not text or not text.strip():
            raise EmbeddingError("Cannot embed empty text")

        def _embed():
            response = self._client.embeddings.create(
                model=self.model,
                input=text,
            )
            return response.data[0].embedding

        return self._call_with_retry(_embed)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts."""
        if not texts:
            return []

        # Filter empty texts
        valid_texts = [(i, t) for i, t in enumerate(texts) if t and t.strip()]
        if not valid_texts:
            raise EmbeddingError("All texts are empty")

        all_embeddings = [None] * len(texts)

        # Process in batches
        indices = [i for i, _ in valid_texts]
        filtered_texts = [t for _, t in valid_texts]

        for i in range(0, len(filtered_texts), self.batch_size):
            batch_texts = filtered_texts[i : i + self.batch_size]
            batch_indices = indices[i : i + self.batch_size]

            def _embed_batch():
                response = self._client.embeddings.create(
                    model=self.model,
                    input=batch_texts,
                )
                return response

            response = self._call_with_retry(_embed_batch)

            # Sort by index to maintain order within batch
            sorted_data = sorted(response.data, key=lambda x: x.index)
            for j, data in enumerate(sorted_data):
                all_embeddings[batch_indices[j]] = data.embedding

        # Handle any texts that were empty (shouldn't happen after filtering, but defensive)
        for i, emb in enumerate(all_embeddings):
            if emb is None:
                all_embeddings[i] = [0.0] * self.EMBEDDING_DIM

        return all_embeddings

    def embed_chunks(self, chunks: list[Chunk]) -> list[Chunk]:
        """
        Generate embeddings for chunks and return chunks with embeddings set.

        Args:
            chunks: List of Chunk objects without embeddings

        Returns:
            List of Chunk objects with embeddings set
        """
        if not chunks:
            return []

        texts = [chunk.text for chunk in chunks]
        embeddings = self.embed_texts(texts)

        # Create new chunks with embeddings
        embedded_chunks = []
        for chunk, embedding in zip(chunks, embeddings):
            embedded_chunk = chunk.model_copy()
            embedded_chunk.embedding = embedding
            embedded_chunks.append(embedded_chunk)

        return embedded_chunks

    def embed_query(self, query: str) -> list[float]:
        """
        Generate embedding for a search query.

        This is a convenience method that's identical to embed_text,
        but named for clarity when used in search contexts.
        """
        return self.embed_text(query)
