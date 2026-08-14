"""Contract tests for the OpenAI-compatible client implementations.

These exercise the live-API boundary with injected fake clients — no network
(Constitution Art. II). Covers chat, distillation parsing, embedding cache.
"""

from __future__ import annotations

from datetime import UTC, datetime

from study_agent.config import Settings
from study_agent.llm.client import DistillMeta, OpenAICompatibleClient
from study_agent.llm.embeddings import OpenAICompatibleEmbeddings
from study_agent.schemas import ChatMessage, ChatRole


class _FakeChatChoice:
    def __init__(self, content: str) -> None:
        self.message = type("M", (), {"content": content})()


class _FakeUsage:
    def __init__(self, p: int, c: int) -> None:
        self.prompt_tokens = p
        self.completion_tokens = c


class _FakeChatResp:
    def __init__(self, content: str) -> None:
        self.choices = [_FakeChatChoice(content)]
        self.usage = _FakeUsage(12, 8)


class _FakeOpenAI:
    def __init__(self, chat_content: str = "hello") -> None:
        self._chat_content = chat_content
        self.embed_calls = 0
        self.chat = self  # type: ignore[assignment]
        self.completions = self  # type: ignore[assignment]
        self.embeddings = self  # type: ignore[assignment]

    def create(self, **kwargs: object) -> object:
        if "messages" in kwargs:
            return _FakeChatResp(self._chat_content)
        # embeddings path
        self.embed_calls += 1
        texts = kwargs.get("input", [])
        return type(
            "R",
            (),
            {"data": [type("D", (), {"embedding": [0.1, 0.2, 0.3]})() for _ in texts]},
        )()


def _settings() -> Settings:
    return Settings(
        llm_base_url="http://x",
        llm_api_key="k",
        llm_model="m",
        embedding_model="e",
        embedding_dim=3,
    )


def test_chat_returns_content_and_usage() -> None:
    fake = _FakeOpenAI(chat_content="GMP 讲解")
    client = OpenAICompatibleClient(_settings(), client=fake)
    result = client.chat([ChatMessage(role=ChatRole.USER, content="q")])
    assert result.content == "GMP 讲解"
    assert result.usage.prompt_tokens == 12
    assert result.usage.completion_tokens == 8


def test_distill_uses_chat_and_parses() -> None:
    payload = '{"title":"T","tags":["go"],"document":"D","mastery_level":"已掌握"}'
    fake = _FakeOpenAI(chat_content=payload)
    client = OpenAICompatibleClient(_settings(), client=fake)
    now = datetime.now(UTC)
    draft = client.distill_card(
        [ChatMessage(role=ChatRole.USER, content="q")],
        DistillMeta(user_id="u", start_time=now, end_time=now),
    )
    assert draft.title == "T"
    assert draft.tags == ["go"]


def test_embeddings_equal_length_and_dimension() -> None:
    fake = _FakeOpenAI()
    emb = OpenAICompatibleEmbeddings(_settings(), client=fake)
    out = emb.embed(["a", "b", "c"])
    assert len(out) == 3
    assert all(len(v) == 3 for v in out)


def test_embeddings_cache_avoids_repeat_call() -> None:
    fake = _FakeOpenAI()
    emb = OpenAICompatibleEmbeddings(_settings(), client=fake)
    emb.embed(["same"])
    emb.embed(["same"])  # should hit cache
    emb.embed(["same", "other"])  # one new call for "other"
    assert fake.embed_calls == 2
