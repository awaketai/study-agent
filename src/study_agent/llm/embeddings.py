"""Embedding client boundary (Constitution Art. I decoupling).

``EmbeddingClient`` is the Protocol the rest of the code depends on; the
OpenAI-compatible implementation is the default. Tests inject
``HashingEmbeddings`` (see ``tests/fixtures/doubles.py``) so CI never calls a
live API (Art. II).
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Sequence
from hashlib import sha256
from typing import Protocol, runtime_checkable

from study_agent.config import Settings, get_settings
from study_agent.errors import EmbeddingClientError


@runtime_checkable
class EmbeddingClient(Protocol):
    """Contract: turn text into fixed-dimension vectors (see contracts/)."""

    @property
    def dimension(self) -> int:
        """Vector dimensionality (used to size the FAISS index)."""
        ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed each text; ``len(out) == len(texts)`` and dims are constant."""
        ...


class _EmbeddingCache:
    """LRU cache keyed by text hash (Constitution Art. IV)."""

    def __init__(self, maxsize: int = 512) -> None:
        self._store: OrderedDict[str, list[float]] = OrderedDict(maxsize=maxsize)  # type: ignore[arg-type]
        self._maxsize = maxsize

    def get(self, key: str) -> list[float] | None:
        if key in self._store:
            self._store.move_to_end(key)
            return self._store[key]
        return None

    def set(self, key: str, value: list[float]) -> None:
        self._store[key] = value
        self._store.move_to_end(key)
        while len(self._store) > self._maxsize:
            self._store.popitem(last=False)


def _hash_text(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


class OpenAICompatibleEmbeddings:
    """Default embedding client using an OpenAI-compatible endpoint.

    The embedding endpoint may be a *different provider* than chat (some chat
    providers, e.g. DeepSeek, offer no embeddings). Configure it via
    ``embedding_base_url`` / ``embedding_api_key`` (fall back to chat values).
    """

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        client: object | None = None,
        cache_size: int = 512,
    ) -> None:
        self._settings = settings or get_settings()
        self._cache = _EmbeddingCache(maxsize=cache_size)
        if client is not None:
            self._client = client
        else:  # pragma: no cover - exercised in live mode only
            from openai import OpenAI

            self._client = OpenAI(
                base_url=self._settings.effective_embedding_base_url,
                api_key=self._settings.effective_embedding_api_key or "EMPTY",
                timeout=self._settings.llm_timeout_s,
            )

    @property
    def dimension(self) -> int:
        return self._settings.embedding_dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        results: list[list[float] | None] = [None] * len(texts)
        misses: list[tuple[int, str]] = []
        for idx, text in enumerate(texts):
            cached = self._cache.get(_hash_text(text))
            if cached is not None:
                results[idx] = cached
            else:
                misses.append((idx, text))
        if misses:
            fresh = self._call_api([t for _, t in misses])
            for (idx, text), vec in zip(misses, fresh, strict=True):
                results[idx] = vec
                self._cache.set(_hash_text(text), vec)
        # All slots filled by now.
        return [r if r is not None else [] for r in results]

    def _call_api(self, texts: list[str]) -> list[list[float]]:  # pragma: no cover
        try:
            resp = self._client.embeddings.create(  # type: ignore[attr-defined]
                model=self._settings.embedding_model, input=texts
            )
            vectors = [list(map(float, d.embedding)) for d in resp.data]
        except Exception as exc:  # noqa: BLE001
            raise EmbeddingClientError(str(exc)) from exc
        for vec in vectors:
            if len(vec) != self._settings.embedding_dim:
                raise EmbeddingClientError(
                    f"embedding model {self._settings.embedding_model} returned "
                    f"{len(vec)}-dim vectors but STUDY_AGENT_EMBEDDING_DIM="
                    f"{self._settings.embedding_dim}; set it to {len(vec)}"
                )
        return vectors


__all__ = ["EmbeddingClient", "OpenAICompatibleEmbeddings"]
