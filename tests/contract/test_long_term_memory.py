"""Contract tests for LongTermMemory / FaissLongTermMemory (T022).

Uses HashingEmbeddings for determinism (Constitution Art. II: no live API).
"""

from __future__ import annotations

from datetime import UTC, datetime

from study_agent.memory.long_term import FaissLongTermMemory
from study_agent.schemas import (
    KnowledgeCard,
    KnowledgeCardMetadata,
    MasteryLevel,
)
from tests.fixtures.doubles import HashingEmbeddings


def _card(
    document: str,
    *,
    title: str = "t",
    tags: list[str] | None = None,
    mastery: MasteryLevel = MasteryLevel.MASTERED,
    user_id: str = "u1",
) -> KnowledgeCard:
    now = datetime.now(UTC)
    return KnowledgeCard(
        card_id=-1,
        document=document,
        metadata=KnowledgeCardMetadata(
            title=title,
            tags=tags or ["go"],
            start_time=now,
            end_time=now,
            mastery_level=mastery,
            user_id=user_id,
        ),
    )


def test_add_then_retrieve_hits_related_card(tmp_path) -> None:  # type: ignore[no-untyped-def]
    mem = FaissLongTermMemory(HashingEmbeddings(64), data_dir=tmp_path)
    cid = mem.add(_card("Go GMP 调度 模型 原理"))
    assert cid == 0
    hits = mem.retrieve("GMP 调度", "u1")
    assert len(hits) == 1
    assert hits[0].card_id == 0


def test_empty_store_returns_empty_list(tmp_path) -> None:  # type: ignore[no-untyped-def]
    mem = FaissLongTermMemory(HashingEmbeddings(64), data_dir=tmp_path)
    assert mem.retrieve("anything", "u1") == []


def test_user_isolation(tmp_path) -> None:  # type: ignore[no-untyped-def]
    mem = FaissLongTermMemory(HashingEmbeddings(64), data_dir=tmp_path)
    mem.add(_card("Go channel 原理 并发", user_id="alice"))
    # Bob must not retrieve Alice's card.
    assert mem.retrieve("channel", "bob") == []
    # Alice can.
    assert len(mem.retrieve("channel", "alice")) == 1


def test_tag_filter_restricts_results(tmp_path) -> None:  # type: ignore[no-untyped-def]
    mem = FaissLongTermMemory(HashingEmbeddings(64), data_dir=tmp_path)
    mem.add(_card("Go channel 原理", tags=["go", "并发"]))
    mem.add(_card("Redis 跳表 原理", tags=["redis"]))
    go_hits = mem.retrieve("原理", "u1", tag_filter=["redis"])
    assert all(h.card_id != 0 for h in go_hits)  # only the redis card
    titles = {h.document for h in go_hits}
    assert any("Redis" in t for t in titles)
    assert not any("Go channel" in t for t in titles)


def test_retrieval_is_cached_and_invalidated_on_add(tmp_path) -> None:  # type: ignore[no-untyped-def]
    mem = FaissLongTermMemory(HashingEmbeddings(64), data_dir=tmp_path)
    mem.add(_card("Go channel 并发"))
    first = mem.retrieve("channel", "u1")
    second = mem.retrieve("channel", "u1")  # cache hit
    assert [h.card_id for h in first] == [h.card_id for h in second]
    # Adding a new card invalidates the cache.
    mem.add(_card("Go channel 队列"))
    third = mem.retrieve("channel", "u1")
    assert len(third) == 2


def test_persistence_across_instances(tmp_path) -> None:  # type: ignore[no-untyped-def]
    mem1 = FaissLongTermMemory(HashingEmbeddings(64), data_dir=tmp_path)
    mem1.add(_card("Go channel 持久化"))
    mem2 = FaissLongTermMemory(HashingEmbeddings(64), data_dir=tmp_path)
    assert len(mem2.retrieve("channel", "u1")) == 1


class _LyingEmbeddings:
    """Declares one dimension but returns another (config drift double)."""

    def __init__(self, real: int, declared: int) -> None:
        self._inner = HashingEmbeddings(real)
        self.dimension = declared

    def embed(self, texts):  # type: ignore[no-untyped-def]
        return self._inner.embed(texts)


def test_add_reports_dimension_mismatch_with_clear_message(tmp_path) -> None:  # type: ignore[no-untyped-def]
    import pytest

    from study_agent.errors import MemoryStoreError

    mem = FaissLongTermMemory(_LyingEmbeddings(real=32, declared=64), data_dir=tmp_path)
    with pytest.raises(MemoryStoreError) as excinfo:
        mem.add(_card("Go channel 维度不匹配"))
    msg = str(excinfo.value)
    assert "32" in msg and "64" in msg  # actual vs index dims
