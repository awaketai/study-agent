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
    def __init__(self, chat_content: str = "hello", *, scripted: list[str] | None = None) -> None:
        self._chat_content = chat_content
        self._scripted = list(scripted) if scripted else None
        self.embed_calls = 0
        self.chat_create_calls: list[dict[str, object]] = []
        self.chat = self  # type: ignore[assignment]
        self.completions = self  # type: ignore[assignment]
        self.embeddings = self  # type: ignore[assignment]

    def create(self, **kwargs: object) -> object:
        if "messages" in kwargs:
            self.chat_create_calls.append(dict(kwargs))
            content = (
                self._scripted.pop(0)
                if self._scripted
                else self._chat_content
            )
            return _FakeChatResp(content)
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
        llm_disable_thinking=False,  # pin: local .env must not leak into tests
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


def test_embed_rejects_dimension_mismatch_with_hint() -> None:
    # Fake returns 3-dim vectors while settings declare 4 — must fail loudly
    # at the embedding boundary, not as an empty FAISS assert later.
    import pytest

    from study_agent.errors import EmbeddingClientError

    fake = _FakeOpenAI()
    settings = _settings().model_copy(update={"embedding_dim": 4})
    emb = OpenAICompatibleEmbeddings(settings, client=fake)
    with pytest.raises(EmbeddingClientError) as excinfo:
        emb.embed(["sds"])
    msg = str(excinfo.value)
    assert "3" in msg and "4" in msg  # actual vs configured dims
    assert "STUDY_AGENT_EMBEDDING_DIM" in msg


# --- thinking control (reasoning models can burn minutes before answering) ---

def test_chat_sends_disable_thinking_when_enabled() -> None:
    fake = _FakeOpenAI()
    settings = _settings().model_copy(update={"llm_disable_thinking": True})
    client = OpenAICompatibleClient(settings, client=fake)
    client.chat([ChatMessage(role=ChatRole.USER, content="q")])
    assert fake.chat_create_calls[0]["extra_body"] == {"thinking": {"type": "disabled"}}


def test_chat_omits_extra_body_when_thinking_not_disabled() -> None:
    fake = _FakeOpenAI()
    client = OpenAICompatibleClient(_settings(), client=fake)
    client.chat([ChatMessage(role=ChatRole.USER, content="q")])
    assert "extra_body" not in fake.chat_create_calls[0]


# --- distillation robustness (invalid JSON escapes from C-source content) ---

def test_distill_requests_json_response_format() -> None:
    payload = '{"title":"T","tags":["go"],"document":"D","mastery_level":"已掌握"}'
    fake = _FakeOpenAI(chat_content=payload)
    client = OpenAICompatibleClient(_settings(), client=fake)
    now = datetime.now(UTC)
    client.distill_card(
        [ChatMessage(role=ChatRole.USER, content="q")],
        DistillMeta(user_id="u", start_time=now, end_time=now),
    )
    assert fake.chat_create_calls[0]["response_format"] == {"type": "json_object"}


def test_parse_draft_repairs_invalid_escapes() -> None:
    # LLM writes C-string content like \0 verbatim into JSON (invalid escape).
    from study_agent.llm.client import _parse_draft

    raw = (
        '{"title":"SDS","tags":["redis"],'
        '"document":"C 字符串以 \\0 结尾，sds 无需此约束","mastery_level":"已掌握"}'
    )
    draft = _parse_draft(raw)
    assert draft.title == "SDS"
    assert "\\0" in draft.document


def test_parse_draft_keeps_valid_escaped_backslash_intact() -> None:
    # "\\0" is ALREADY valid JSON (decodes to \0) — repair must not corrupt it.
    from study_agent.llm.client import _parse_draft

    raw = (
        '{"title":"SDS","tags":["redis"],'
        '"document":"sds 依赖\\\\0 隐式转换","mastery_level":"已掌握"}'
    )
    draft = _parse_draft(raw)
    assert draft.document == "sds 依赖\\0 隐式转换"


def test_parse_draft_repairs_odd_backslash_runs() -> None:
    # "\\\0" (3 backslashes): pair-aware repair must yield valid JSON.
    from study_agent.llm.client import _parse_draft

    raw = '{"title":"SDS","tags":["redis"],"document":"以\\\\\\0 结尾","mastery_level":"已掌握"}'
    draft = _parse_draft(raw)
    assert draft.document.endswith("\\0 结尾")


def test_distill_retries_once_on_invalid_json() -> None:
    good = '{"title":"T","tags":["go"],"document":"D","mastery_level":"已掌握"}'
    fake = _FakeOpenAI(scripted=["not json at all {{{", good])
    client = OpenAICompatibleClient(_settings(), client=fake)
    now = datetime.now(UTC)
    draft = client.distill_card(
        [ChatMessage(role=ChatRole.USER, content="q")],
        DistillMeta(user_id="u", start_time=now, end_time=now),
    )
    assert draft.title == "T"
    assert len(fake.chat_create_calls) == 2
