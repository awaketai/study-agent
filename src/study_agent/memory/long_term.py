"""Long-term memory: RAG over FAISS + JSON metadata side-store (research R2).

FAISS stores only vectors keyed by an int ``card_id``; card metadata lives in
``<data_dir>/<user_id>/metadata.json``. Per-user isolation is enforced in both
the index file and metadata. Retrieval results are cached by
``(query_emb, user_id, top_k, tag_filter)`` (Constitution Art. IV).
"""

from __future__ import annotations

import json
from collections import OrderedDict
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import numpy as np

from study_agent.errors import MemoryStoreError
from study_agent.llm.embeddings import EmbeddingClient
from study_agent.schemas import (
    KnowledgeCard,
    MasteryLevel,
    RetrievedMemory,
)


@runtime_checkable
class LongTermMemory(Protocol):
    """Contract: add cards + RAG retrieve (see contracts/memory-stores.md)."""

    def add(self, card: KnowledgeCard) -> int: ...

    def retrieve(
        self,
        query: str,
        user_id: str,
        *,
        top_k: int = 5,
        tag_filter: list[str] | None = None,
    ) -> list[RetrievedMemory]: ...


class _RetrievalCache:
    """Bounded LRU keyed by a tuple of (emb-tuple, user_id, top_k, tag_filter)."""

    def __init__(self, maxsize: int = 128) -> None:
        self._store: OrderedDict[tuple[Any, ...], list[RetrievedMemory]] = OrderedDict()
        self._maxsize = maxsize

    def get(self, key: tuple[Any, ...]) -> list[RetrievedMemory] | None:
        if key in self._store:
            self._store.move_to_end(key)
            return self._store[key]
        return None

    def set(self, key: tuple[Any, ...], value: list[RetrievedMemory]) -> None:
        self._store[key] = value
        self._store.move_to_end(key)
        while len(self._store) > self._maxsize:
            self._store.popitem(last=False)


class FaissLongTermMemory:
    """Default long-term memory: per-user FAISS index + JSON metadata."""

    def __init__(
        self,
        embeddings: EmbeddingClient,
        *,
        data_dir: str | Path = "data",
        cache_size: int = 128,
    ) -> None:
        self._embeddings = embeddings
        self._root = Path(data_dir)
        self._cache = _RetrievalCache(maxsize=cache_size)
        self._dim = embeddings.dimension

    # --- paths ---

    def _user_dir(self, user_id: str) -> Path:
        return self._root / user_id

    def _index_path(self, user_id: str) -> Path:
        return self._user_dir(user_id) / "index.faiss"

    def _meta_path(self, user_id: str) -> Path:
        return self._user_dir(user_id) / "metadata.json"

    # --- metadata side-store (JSON) ---

    def _load_meta(self, user_id: str) -> tuple[dict[int, dict[str, Any]], int]:
        path = self._meta_path(user_id)
        if not path.is_file():
            return {}, 0
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            raise MemoryStoreError(f"cannot read metadata for {user_id}: {exc}") from exc
        cards = {int(k): v for k, v in raw.get("cards", {}).items()}
        next_id = int(raw.get("next_id", max(cards, default=-1) + 1))
        return cards, next_id

    def _save_meta(self, user_id: str, cards: dict[int, dict[str, Any]], next_id: int) -> None:
        path = self._meta_path(user_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            path.write_text(
                json.dumps({"cards": cards, "next_id": next_id}, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            raise MemoryStoreError(f"cannot write metadata for {user_id}: {exc}") from exc

    # --- FAISS index ---

    def _load_index(self, user_id: str) -> Any:  # noqa: ANN401
        import faiss

        path = self._index_path(user_id)
        if path.is_file():
            try:
                return faiss.read_index(str(path))
            except Exception as exc:  # noqa: BLE001
                raise MemoryStoreError(f"index corrupt for {user_id}: {exc}") from exc
        return faiss.IndexFlatIP(self._dim)

    def _save_index(self, user_id: str, index: Any) -> None:  # noqa: ANN401
        import faiss

        path = self._index_path(user_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            faiss.write_index(index, str(path))
        except Exception as exc:  # noqa: BLE001
            raise MemoryStoreError(f"cannot write index for {user_id}: {exc}") from exc

    # --- public API ---

    def add(self, card: KnowledgeCard) -> int:
        """Persist a card: embed document → FAISS, metadata → JSON. Returns id."""
        user_id = card.metadata.user_id
        vec = self._embeddings.embed([card.document])[0]
        cards, next_id = self._load_meta(user_id)
        card_id = next_id
        index = self._load_index(user_id)
        if len(vec) != index.d:
            # Config drift (e.g. embedding model swapped) — fail with the
            # numbers instead of FAISS's bare assert (empty message).
            raise MemoryStoreError(
                f"embedding dimension {len(vec)} does not match index "
                f"dimension {index.d} for {user_id}; fix "
                f"STUDY_AGENT_EMBEDDING_DIM or rebuild {self._index_path(user_id)}"
            )
        try:
            index.add(np.array([vec], dtype="float32"))
        except Exception as exc:  # noqa: BLE001
            raise MemoryStoreError(f"faiss add failed: {exc}") from exc
        cards[card_id] = {
            "title": card.metadata.title,
            "tags": list(card.metadata.tags),
            "start_time": card.metadata.start_time.isoformat(),
            "end_time": card.metadata.end_time.isoformat(),
            "mastery_level": card.metadata.mastery_level.value,
            "user_id": user_id,
            "document": card.document,
        }
        self._save_meta(user_id, cards, card_id + 1)
        self._save_index(user_id, index)
        self._cache._store.clear()  # invalidate on write
        return card_id

    def retrieve(
        self,
        query: str,
        user_id: str,
        *,
        top_k: int = 5,
        tag_filter: list[str] | None = None,
    ) -> list[RetrievedMemory]:
        """RAG retrieve this user's cards, optionally hard-filtered by tags."""
        query_vec = self._embeddings.embed([query])[0]
        cache_key = (tuple(query_vec), user_id, top_k, tuple(sorted(tag_filter or [])))
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        cards, _ = self._load_meta(user_id)
        if not cards:
            return []
        index = self._load_index(user_id)
        if index.ntotal == 0:
            return []

        # Hard tag filter (FR-006): restrict candidate ids before ANN.
        candidate_ids = list(cards.keys())
        if tag_filter:
            wanted = {t.lower() for t in tag_filter}
            candidate_ids = [
                cid
                for cid in candidate_ids
                if wanted & {t.lower() for t in cards[cid]["tags"]}
            ]
            if not candidate_ids:
                return []

        k = min(top_k, index.ntotal)
        try:
            scores, ids = index.search(np.array([query_vec], dtype="float32"), k)
        except Exception as exc:  # noqa: BLE001
            raise MemoryStoreError(f"faiss search failed: {exc}") from exc

        out: list[RetrievedMemory] = []
        for score, cid in zip(scores[0], ids[0], strict=True):
            if cid < 0 or cid not in cards:
                continue
            if cid not in candidate_ids:
                continue
            meta = cards[cid]
            normalized = float(max(score, 0.0))  # cosine/IP can be [-1,1]
            if normalized > 1.0:
                normalized = 1.0
            out.append(
                RetrievedMemory(
                    card_id=int(cid),
                    document=meta["document"],
                    mastery_level=_parse_mastery(meta["mastery_level"]),
                    tags=list(meta["tags"]),
                    score=normalized,
                )
            )
        self._cache.set(cache_key, out)
        return out


def _parse_mastery(value: str) -> MasteryLevel:
    return MasteryLevel.from_label(value)


__all__ = ["LongTermMemory", "FaissLongTermMemory"]
