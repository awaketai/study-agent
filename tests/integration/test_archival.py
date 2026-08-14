"""Integration test for US3 archival flow (T031).

Verifies: distill → write → clear short-term → retrievable; and that a bad
distillation yields ARCHIVE_FAILED graceful degradation (Art. III).
"""

from __future__ import annotations

from study_agent.assembler import PromptAssembler
from study_agent.llm.client import DistillMeta
from study_agent.memory.long_term import FaissLongTermMemory
from study_agent.orchestrator.graph import StudyAgent
from study_agent.orchestrator.state import ConversationState
from study_agent.schemas import (
    KnowledgeCardDraft,
    MasteryLevel,
    ResponseStatus,
    SessionState,
)
from tests.fixtures.doubles import HashingEmbeddings, RecordReplayLLMClient


def _draft() -> KnowledgeCardDraft:
    return KnowledgeCardDraft(
        title="Go Channel",
        tags=["go", "并发"],
        document="用户提问：channel？ 核心解答：goroutine 通信机制。",
        mastery_level=MasteryLevel.NEEDS_WORK,
    )


def test_archival_persists_card_and_clears_short_term(tmp_path) -> None:
    embeddings = HashingEmbeddings(64)
    long_term = FaissLongTermMemory(embeddings, data_dir=tmp_path)
    agent = StudyAgent(
        llm=RecordReplayLLMClient(chat=lambda m: "channel 讲解", distill=_draft()),
        embeddings=embeddings,
        long_term=long_term,
        assembler=PromptAssembler(),
    )
    state = ConversationState.fresh("u1")
    agent.handle_turn(state, "讲讲 Go channel")
    assert len(state.short_term) == 2

    resp = agent.handle_turn(state, "结束")
    assert resp.status is ResponseStatus.OK
    assert resp.session_state is SessionState.ENDED
    # Short-term cleared after archival.
    assert len(state.short_term) == 0
    # Card is retrievable in long-term memory.
    assert len(long_term.retrieve("channel", "u1")) == 1


def test_archival_failed_on_bad_distillation(tmp_path) -> None:
    embeddings = HashingEmbeddings(64)
    long_term = FaissLongTermMemory(embeddings, data_dir=tmp_path)

    from study_agent.errors import DistillError

    class FailingLLM(RecordReplayLLMClient):
        def distill_card(self, conversation, meta: DistillMeta) -> KnowledgeCardDraft:  # type: ignore[override]
            raise DistillError("bad json")

    agent = StudyAgent(
        llm=FailingLLM(chat=lambda m: "讲解"),
        embeddings=embeddings,
        long_term=long_term,
        assembler=PromptAssembler(),
    )
    state = ConversationState.fresh("u1")
    agent.handle_turn(state, "讲讲 redis")
    resp = agent.handle_turn(state, "结束")
    assert resp.status is ResponseStatus.DEGRADED
    assert resp.session_state is SessionState.ARCHIVE_FAILED
    # Short-term still cleared even on failure.
    assert len(state.short_term) == 0
    # Nothing persisted.
    assert long_term.retrieve("redis", "u1") == []


def test_empty_session_ends_without_card(tmp_path) -> None:
    embeddings = HashingEmbeddings(64)
    long_term = FaissLongTermMemory(embeddings, data_dir=tmp_path)
    agent = StudyAgent(
        llm=RecordReplayLLMClient(chat=lambda m: "x"),
        embeddings=embeddings,
        long_term=long_term,
        assembler=PromptAssembler(),
    )
    state = ConversationState.fresh("u1")
    resp = agent.handle_turn(state, "结束")
    assert resp.session_state is SessionState.ENDED
    assert long_term.retrieve("anything", "u1") == []
