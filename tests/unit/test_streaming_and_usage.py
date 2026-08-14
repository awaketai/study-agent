"""Streaming + token accounting tests (T039/T040, Constitution Art. III/IV)."""

from __future__ import annotations

from study_agent.assembler import PromptAssembler
from study_agent.llm.client import OpenAICompatibleClient
from study_agent.orchestrator.graph import StudyAgent
from study_agent.orchestrator.state import ConversationState
from study_agent.schemas import ChatMessage, ChatRole
from tests.fixtures.doubles import HashingEmbeddings, RecordReplayLLMClient


def test_token_usage_propagates_to_response() -> None:
    agent = StudyAgent(
        llm=RecordReplayLLMClient(chat=lambda m: "ok"),
        embeddings=HashingEmbeddings(),
        long_term=None,
        assembler=PromptAssembler(),
    )
    state = ConversationState.fresh("u1")
    resp = agent.handle_turn(state, "q")
    assert resp.usage is not None
    assert resp.usage.total > 0  # scripted client returns nonzero usage


class _FakeStreamResp:
    def __init__(self, chunks: list[str]) -> None:
        self._chunks = chunks

    def __iter__(self):  # type: ignore[no-untyped-def]
        for c in self._chunks:
            yield type(
                "E",
                (),
                {
                    "choices": [
                        type(
                            "C",
                            (),
                            {"delta": type("D", (), {"content": c})()},
                        )()
                    ]
                },
            )()


class _FakeStreamOpenAI:
    def __init__(self, chunks: list[str]) -> None:
        self._chunks = chunks
        self.chat = self  # type: ignore[assignment]
        self.completions = self  # type: ignore[assignment]

    def create(self, *, stream: bool = False, **kwargs: object) -> object:
        if stream:
            return _FakeStreamResp(self._chunks)
        raise AssertionError("non-stream create not expected")


def test_stream_chat_yields_chunks() -> None:
    from study_agent.config import Settings

    fake = _FakeStreamOpenAI(["Hel", "lo ", "world"])
    settings = Settings(llm_api_key="k", embedding_dim=3)
    client = OpenAICompatibleClient(settings, client=fake)
    chunks = list(
        client.stream_chat([ChatMessage(role=ChatRole.USER, content="hi")])
    )
    assert chunks == ["Hel", "lo ", "world"]
