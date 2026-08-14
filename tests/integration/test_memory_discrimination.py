"""Integration test for US4: memory discrimination / anti-hallucination (T036).

FR-013: irrelevant retrieved memories (low similarity) MUST be dropped before
assembly and surfaced as a warning, while the agent still answers (status=ok).
"""

from __future__ import annotations

from study_agent.assembler import PromptAssembler
from study_agent.orchestrator.graph import StudyAgent
from study_agent.orchestrator.state import ConversationState
from study_agent.schemas import MasteryLevel, ResponseStatus, RetrievedMemory
from tests.fixtures.doubles import HashingEmbeddings, RecordReplayLLMClient


def test_discriminate_drops_low_relevance_memory() -> None:
    """A retrieved memory below the relevance floor is dropped + warned."""
    agent = StudyAgent(
        llm=RecordReplayLLMClient(chat=lambda m: "ok"),
        embeddings=HashingEmbeddings(),
        long_term=None,
        assembler=PromptAssembler(),
    )
    warnings: list[str] = []
    noise = RetrievedMemory(
        card_id=99,
        document="完全无关：今天天气不错",
        mastery_level=MasteryLevel.MASTERED,
        tags=["off-topic"],
        score=0.01,
    )
    kept = agent._discriminate([noise], warnings)
    assert kept == []
    assert any("忽略" in w for w in warnings)


def test_discrimination_in_handle_turn_warns_and_answers() -> None:
    """End-to-end: irrelevant retrieved cards yield a warning but an ok reply."""

    class StubLongTerm:
        def retrieve(self, query, user_id, *, top_k=5, tag_filter=None):  # type: ignore[no-untyped-def]
            return [
                RetrievedMemory(
                    card_id=1,
                    document="无关：烹饪技巧",
                    mastery_level=MasteryLevel.MASTERED,
                    tags=["cooking"],
                    score=0.02,
                )
            ]

        def add(self, card):  # type: ignore[no-untyped-def]
            return 0

    agent = StudyAgent(
        llm=RecordReplayLLMClient(chat=lambda m: "解答 GMP……"),
        embeddings=HashingEmbeddings(),
        long_term=StubLongTerm(),  # type: ignore[arg-type]
        assembler=PromptAssembler(),
    )
    state = ConversationState.fresh("u1")
    resp = agent.handle_turn(state, "Go 的 GMP 是什么？")
    assert resp.status is ResponseStatus.DEGRADED  # warning → degraded
    assert any("忽略" in w for w in resp.warnings)
    assert "解答 GMP" in resp.content


def test_relevant_memory_is_kept_silently() -> None:
    """High-relevance memory is kept and produces no discrimination warning."""
    agent = StudyAgent(
        llm=RecordReplayLLMClient(chat=lambda m: "ok"),
        embeddings=HashingEmbeddings(),
        long_term=None,
        assembler=PromptAssembler(),
    )
    warnings: list[str] = []
    good = RetrievedMemory(
        card_id=1,
        document="Go channel 并发",
        mastery_level=MasteryLevel.MASTERED,
        tags=["go"],
        score=0.9,
    )
    kept = agent._discriminate([good], warnings)
    assert kept == [good]
    assert warnings == []
