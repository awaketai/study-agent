"""Contract tests for EmbeddingClient (T023): shape + cache (Art. II)."""

from __future__ import annotations

from tests.fixtures.doubles import HashingEmbeddings


def test_dimension_matches_constructor() -> None:
    emb = HashingEmbeddings(dimension=32)
    assert emb.dimension == 32
    vecs = emb.embed(["a", "b", "c"])
    assert all(len(v) == 32 for v in vecs)


def test_output_length_matches_input() -> None:
    emb = HashingEmbeddings(16)
    assert len(emb.embed([])) == 0
    assert len(emb.embed(["x"])) == 1
    assert len(emb.embed(["x", "y", "z"])) == 3


def test_identical_text_is_stable() -> None:
    emb = HashingEmbeddings(16)
    a = emb.embed(["repeat repeat"])[0]
    b = emb.embed(["repeat repeat"])[0]
    assert a == b


def test_protocol_satisfied() -> None:
    from study_agent.llm.embeddings import EmbeddingClient

    assert isinstance(HashingEmbeddings(), EmbeddingClient)
