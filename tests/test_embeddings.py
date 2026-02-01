"""Tests for EmbeddingGenerator."""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from src.db.vector_store import Chunk


class TestEmbeddingGenerator:
    """Tests for EmbeddingGenerator class."""

    def test_init_requires_api_key(self):
        """Test that initialization requires an API key."""
        with patch("src.pipeline.embeddings.config") as mock_config:
            mock_config.openai_api_key = ""

            from src.pipeline.embeddings import EmbeddingGenerator
            from src.exceptions import APIKeyMissingError

            with pytest.raises(APIKeyMissingError):
                EmbeddingGenerator()

    def test_init_with_api_key(self):
        """Test initialization with API key."""
        with patch("src.pipeline.embeddings.OpenAI") as MockOpenAI:
            from src.pipeline.embeddings import EmbeddingGenerator

            generator = EmbeddingGenerator(api_key="test-key")
            assert generator.api_key == "test-key"
            MockOpenAI.assert_called_once_with(api_key="test-key")

    def test_embed_text(self, mock_openai_client):
        """Test embedding a single text."""
        with patch("src.pipeline.embeddings.OpenAI", return_value=mock_openai_client):
            from src.pipeline.embeddings import EmbeddingGenerator

            generator = EmbeddingGenerator(api_key="test-key")
            generator._client = mock_openai_client

            embedding = generator.embed_text("Hello world")

            assert len(embedding) == 1536
            assert all(isinstance(x, float) for x in embedding)

    def test_embed_texts_batch(self, mock_openai_client):
        """Test embedding multiple texts."""
        with patch("src.pipeline.embeddings.OpenAI", return_value=mock_openai_client):
            from src.pipeline.embeddings import EmbeddingGenerator

            generator = EmbeddingGenerator(api_key="test-key")
            generator._client = mock_openai_client

            texts = ["Hello", "World", "Test"]
            embeddings = generator.embed_texts(texts)

            assert len(embeddings) == 3
            assert all(len(e) == 1536 for e in embeddings)

    def test_embed_texts_empty(self, mock_openai_client):
        """Test embedding empty list."""
        with patch("src.pipeline.embeddings.OpenAI", return_value=mock_openai_client):
            from src.pipeline.embeddings import EmbeddingGenerator

            generator = EmbeddingGenerator(api_key="test-key")

            embeddings = generator.embed_texts([])
            assert embeddings == []

    def test_embed_chunks(self, mock_openai_client):
        """Test embedding Chunk objects."""
        with patch("src.pipeline.embeddings.OpenAI", return_value=mock_openai_client):
            from src.pipeline.embeddings import EmbeddingGenerator

            generator = EmbeddingGenerator(api_key="test-key")
            generator._client = mock_openai_client

            chunks = [
                Chunk(
                    id=f"test_{i}",
                    meeting_id="meeting-1",
                    meeting_title="Test",
                    meeting_date=date(2026, 1, 15),
                    text=f"Content {i}",
                    start_time=0.0,
                    end_time=10.0,
                    chunk_index=i,
                )
                for i in range(3)
            ]

            embedded = generator.embed_chunks(chunks)

            assert len(embedded) == 3
            assert all(c.embedding is not None for c in embedded)
            assert all(len(c.embedding) == 1536 for c in embedded)

    def test_embed_chunks_empty(self, mock_openai_client):
        """Test embedding empty chunk list."""
        with patch("src.pipeline.embeddings.OpenAI", return_value=mock_openai_client):
            from src.pipeline.embeddings import EmbeddingGenerator

            generator = EmbeddingGenerator(api_key="test-key")

            embedded = generator.embed_chunks([])
            assert embedded == []

    def test_embed_query(self, mock_openai_client):
        """Test embedding a search query."""
        with patch("src.pipeline.embeddings.OpenAI", return_value=mock_openai_client):
            from src.pipeline.embeddings import EmbeddingGenerator

            generator = EmbeddingGenerator(api_key="test-key")
            generator._client = mock_openai_client

            embedding = generator.embed_query("What was discussed?")

            assert len(embedding) == 1536

    def test_default_model(self, mock_openai_client):
        """Test default embedding model."""
        with patch("src.pipeline.embeddings.OpenAI", return_value=mock_openai_client):
            from src.pipeline.embeddings import EmbeddingGenerator

            generator = EmbeddingGenerator(api_key="test-key")
            assert generator.model == "text-embedding-3-small"

    def test_custom_model(self, mock_openai_client):
        """Test custom embedding model."""
        with patch("src.pipeline.embeddings.OpenAI", return_value=mock_openai_client):
            from src.pipeline.embeddings import EmbeddingGenerator

            generator = EmbeddingGenerator(
                api_key="test-key",
                model="text-embedding-3-large"
            )
            assert generator.model == "text-embedding-3-large"

    def test_batch_size(self, mock_openai_client):
        """Test custom batch size."""
        with patch("src.pipeline.embeddings.OpenAI", return_value=mock_openai_client):
            from src.pipeline.embeddings import EmbeddingGenerator

            generator = EmbeddingGenerator(api_key="test-key", batch_size=50)
            assert generator.batch_size == 50

    def test_embed_chunks_preserves_data(self, mock_openai_client):
        """Test that embed_chunks preserves original chunk data."""
        with patch("src.pipeline.embeddings.OpenAI", return_value=mock_openai_client):
            from src.pipeline.embeddings import EmbeddingGenerator

            generator = EmbeddingGenerator(api_key="test-key")
            generator._client = mock_openai_client

            original_chunk = Chunk(
                id="test_0",
                meeting_id="meeting-1",
                meeting_title="Test Meeting",
                meeting_date=date(2026, 1, 15),
                speaker="Alice",
                speakers=["Alice", "Bob"],
                text="Important content",
                start_time=10.0,
                end_time=20.0,
                chunk_index=5,
            )

            embedded = generator.embed_chunks([original_chunk])

            assert len(embedded) == 1
            result = embedded[0]
            assert result.id == original_chunk.id
            assert result.meeting_id == original_chunk.meeting_id
            assert result.meeting_title == original_chunk.meeting_title
            assert result.speaker == original_chunk.speaker
            assert result.speakers == original_chunk.speakers
            assert result.text == original_chunk.text
            assert result.start_time == original_chunk.start_time
            assert result.end_time == original_chunk.end_time
            assert result.chunk_index == original_chunk.chunk_index
            assert result.embedding is not None
