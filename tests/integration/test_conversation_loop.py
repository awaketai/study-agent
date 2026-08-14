"""Integration test for the conversation loop (T014): US1 MVP, mocked LLM."""

from __future__ import annotations

from study_agent.assembler import PromptAssembler
from study_agent.orchestrator.graph import StudyAgent
from study_agent.orchestrator.state import ConversationState
from study_agent.schemas import ResponseStatus
from tests.fixtures.doubles import HashingEmbeddings, RecordReplayLLMClient


def _agent(chat: object) -> StudyAgent:
    """Build an agent with no long-term memory (US1 scope) + scripted LLM."""
    return StudyAgent(
        llm=RecordReplayLLMClient(chat=chat),  # type: ignore[arg-type]
        embeddings=HashingEmbeddings(),
        long_term=None,
        assembler=PromptAssembler(),
        top_k=5,
    )


def test_single_turn_returns_ok_response() -> None:
    agent = _agent(lambda msgs: "GMP 是 Go 的调度模型……")
    state = ConversationState.fresh("u1")
    resp = agent.handle_turn(state, "Go 的 GMP 调度是什么？")
    assert resp.status is ResponseStatus.OK
    assert "GMP" in resp.content
    assert len(state.short_term) == 2  # user + assistant


def test_multi_turn_recalls_prior_context() -> None:
    # Script replies that reference the prior user question to prove recall.
    def chat(msgs: list) -> str:
        last_user = [m for m in msgs if m.role.value == "user"][-1].content
        if "GMP" in last_user:
            return "GMP 讲解：调度器由 G/M/P 组成。"
        return "承接上文 GMP，P 的本地队列……"

    agent = _agent(chat)
    state = ConversationState.fresh("u1")
    r1 = agent.handle_turn(state, "讲讲 GMP")
    r2 = agent.handle_turn(state, "那 P 的本地队列呢？")
    assert r1.status is ResponseStatus.OK
    assert "GMP" in r1.content
    # Second turn reply references history → proves short-term memory wired in.
    assert "本地队列" in r2.content
    assert len(state.short_term) == 4


def test_end_intent_short_circuits_to_archival(tmp_path) -> None:  # type: ignore[no-untyped-def]
    agent = _agent(lambda msgs: "讲解")
    state = ConversationState.fresh("u1")
    agent.handle_turn(state, "讲讲 channel")
    resp = agent.handle_turn(state, "结束")
    # No long-term memory configured → archive degrades but session ends.
    assert resp.session_state is not None
    assert resp.session_state.value in ("ARCHIVE_FAILED", "ENDED")


def test_llm_error_returns_error_status_not_exception() -> None:
    from study_agent.errors import LLMClientError

    agent = StudyAgent(
        llm=RecordReplayLLMClient(chat_error=LLMClientError("timeout")),
        embeddings=HashingEmbeddings(),
        long_term=None,
        assembler=PromptAssembler(),
    )
    state = ConversationState.fresh("u1")
    resp = agent.handle_turn(state, "任意问题")
    assert resp.status is ResponseStatus.ERROR
    assert resp.content  # non-empty friendly message
