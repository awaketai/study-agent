"""Contract test for LLMClient (T011).

Constitution Art. II: contract tests validate the interface shape independently
of the OpenAI implementation. Uses the scripted RecordReplayLLMClient double.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from study_agent.llm.client import DistillMeta, LLMClient
from study_agent.schemas import ChatMessage, ChatRole, KnowledgeCardDraft, MasteryLevel
from tests.fixtures.doubles import RecordReplayLLMClient


def _msg(content: str, role: ChatRole = ChatRole.USER) -> ChatMessage:
    return ChatMessage(role=role, content=content)


def test_llm_client_protocol_is_satisfied() -> None:
    """RecordReplayLLMClient must satisfy the LLMClient Protocol."""
    client: LLMClient = RecordReplayLLMClient()
    assert isinstance(client, LLMClient)


def test_chat_returns_llmresult_with_required_fields() -> None:
    client = RecordReplayLLMClient(chat=lambda msgs: "hello world")
    result = client.chat([_msg("hi")])
    assert result.content == "hello world"
    assert result.finish_reason == "stop"
    assert result.usage.total >= 0


def test_chat_records_calls() -> None:
    client = RecordReplayLLMClient(chat=lambda msgs: "ok")
    client.chat([_msg("first"), _msg("second")])
    assert len(client.chat_calls) == 1
    assert len(client.chat_calls[0]) == 2


def test_chat_propagates_injected_error() -> None:
    client = RecordReplayLLMClient(chat_error=RuntimeError("boom"))
    with pytest.raises(RuntimeError):
        client.chat([_msg("hi")])


def test_distill_returns_validated_draft() -> None:
    draft = KnowledgeCardDraft(
        title="t", tags=["go"], document="d", mastery_level=MasteryLevel.MASTERED
    )
    client = RecordReplayLLMClient(distill=draft)
    now = datetime.now(UTC)
    out = client.distill_card(
        [_msg("q")], DistillMeta(user_id="u", start_time=now, end_time=now)
    )
    assert out.title == "t"
    assert out.mastery_level is MasteryLevel.MASTERED
    assert len(client.distill_calls) == 1
