"""LLM client boundary (Constitution Art. I decoupling).

``LLMClient`` is the Protocol the orchestrator depends on for both chat and
knowledge-card distillation. The default implementation talks to an
OpenAI-compatible endpoint. Tests inject ``RecordReplayLLMClient``
(see ``tests/fixtures/doubles.py``) so CI never hits a live API (Art. II).
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

from study_agent.config import Settings, get_settings
from study_agent.errors import DistillError, LLMClientError
from study_agent.schemas import (
    ChatMessage,
    ChatRole,
    KnowledgeCardDraft,
    LLMResult,
    MasteryLevel,
    TokenUsage,
)


@dataclass(frozen=True)
class DistillMeta:
    """Metadata supplied to distillation (filled by the archive layer)."""

    user_id: str
    start_time: datetime
    end_time: datetime


@runtime_checkable
class LLMClient(Protocol):
    """Contract: chat + distillation (see contracts/llm-client.md)."""

    def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        timeout: float | None = None,
    ) -> LLMResult:
        """Generate a single (non-streaming) completion."""
        ...

    def distill_card(
        self,
        conversation: Sequence[ChatMessage],
        meta: DistillMeta,
    ) -> KnowledgeCardDraft:
        """Distill a full conversation into a knowledge-card draft."""
        ...


class StreamingLLMClient(Protocol):
    """Optional capability: token streaming (Constitution Art. IV first-token)."""

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        timeout: float | None = None,
    ) -> Iterator[str]:
        """Yield content chunks as they arrive (lower first-token latency)."""
        ...


class OpenAICompatibleClient:
    """Default LLM client backed by an OpenAI-compatible endpoint."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        client: object | None = None,
        distill_prompt: str = "",
    ) -> None:
        self._settings = settings or get_settings()
        self._distill_prompt = distill_prompt
        if client is not None:
            self._client = client
        else:  # pragma: no cover - live mode only
            from openai import OpenAI

            self._client = OpenAI(
                base_url=self._settings.llm_base_url,
                api_key=self._settings.llm_api_key or "EMPTY",
                timeout=self._settings.llm_timeout_s,
            )

    def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        timeout: float | None = None,
        response_format: dict[str, str] | None = None,
    ) -> LLMResult:
        payload = [{"role": m.role.value, "content": m.content} for m in messages]
        kwargs = self._request_kwargs(response_format)
        try:  # pragma: no cover - network path not exercised in CI
            resp = self._client.chat.completions.create(  # type: ignore[attr-defined]
                model=self._settings.llm_model,
                messages=payload,
                timeout=timeout or self._settings.llm_timeout_s,
                **kwargs,
            )
        except Exception as exc:  # noqa: BLE001  # pragma: no cover
            raise LLMClientError(str(exc)) from exc
        content = resp.choices[0].message.content or ""
        usage = getattr(resp, "usage", None)
        tokens = TokenUsage(
            prompt_tokens=getattr(usage, "prompt_tokens", 0) if usage else 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) if usage else 0,
        )
        return LLMResult(content=content, usage=tokens, finish_reason="stop")

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        timeout: float | None = None,
    ) -> Iterator[str]:
        """Stream content chunks (Art. IV: lower first-token latency)."""
        payload = [{"role": m.role.value, "content": m.content} for m in messages]
        kwargs = self._request_kwargs(None)
        try:  # pragma: no cover - network path not exercised in CI
            stream = self._client.chat.completions.create(  # type: ignore[attr-defined]
                model=self._settings.llm_model,
                messages=payload,
                stream=True,
                timeout=timeout or self._settings.llm_timeout_s,
                **kwargs,
            )
        except Exception as exc:  # noqa: BLE001  # pragma: no cover
            raise LLMClientError(str(exc)) from exc
        for event in stream:  # pragma: no cover
            delta = event.choices[0].delta.content if event.choices else None
            if delta:
                yield delta

    def _request_kwargs(self, response_format: dict[str, str] | None) -> dict[str, object]:
        """Extra request params shared by chat and stream_chat."""
        kwargs: dict[str, object] = {}
        if self._settings.llm_disable_thinking:
            kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
        if response_format is not None:
            kwargs["response_format"] = response_format
        return kwargs

    def distill_card(
        self,
        conversation: Sequence[ChatMessage],
        meta: DistillMeta,
    ) -> KnowledgeCardDraft:
        transcript = "\n".join(f"{m.role.value}: {m.content}" for m in conversation)
        system = self._distill_prompt or _DEFAULT_DISTILL_PROMPT
        user_msg = (
            f"会话元数据: user_id={meta.user_id}, "
            f"start={meta.start_time.isoformat()}, end={meta.end_time.isoformat()}\n"
            f"会话内容:\n{transcript}\n\n请输出 JSON。"
        )
        messages = [
            ChatMessage(role=ChatRole.SYSTEM, content=system),
            ChatMessage(role=ChatRole.USER, content=user_msg),
        ]
        # One retry with error feedback: a bad first draft should not lose the
        # whole session (archival clears short-term memory on final failure).
        last_error: DistillError | None = None
        for _attempt in range(2):  # pragma: no cover - network path not exercised in CI
            try:
                result = self.chat(
                    messages, response_format={"type": "json_object"}
                )
            except LLMClientError:
                raise
            try:
                return _parse_draft(result.content)
            except DistillError as exc:
                last_error = exc
                messages = [
                    *messages,
                    ChatMessage(
                        role=ChatRole.USER,
                        content=f"上一次输出不是合法 JSON（{exc}）。请严格输出合法 JSON。",
                    ),
                ]
        assert last_error is not None
        raise last_error


_DEFAULT_DISTILL_PROMPT = (
    "你是知识点提炼器。将一次学习会话提炼为一张知识点卡片，"
    "严格输出 JSON，字段：title(str), tags(list[str]), document(str), "
    "mastery_level(三选一: 已掌握/有待加强/存在误区)。不要输出 JSON 以外的内容。"
)


# JSON only allows \" \\ \/ \b \f \n \r \t \uXXXX. Models summarizing C-source
# topics write \0 / \xNN verbatim into strings. Repair must be pair-aware: a
# naive regex also corrupts already-valid "\\<char>" pairs into odd runs.
_ESCAPE_CHARS = '"\\/bfnrtu'
_HEX = "0123456789abcdefABCDEF"


def _repair_escapes(text: str) -> str:
    """Escape stray backslashes while leaving valid escape pairs intact."""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        nxt = text[i + 1] if i + 1 < n else ""
        if nxt == "u" and all(c in _HEX for c in text[i + 2 : i + 6]):
            out.append(text[i : i + 6])  # valid \uXXXX
            i += 6
        elif nxt in _ESCAPE_CHARS:
            out.append(ch)
            out.append(nxt)
            i += 2
        elif nxt:
            out.append("\\\\")  # stray backslash: escape it
            out.append(nxt)
            i += 2
        else:  # trailing lone backslash
            out.append("\\\\")
            i += 1
    return "".join(out)


def _parse_draft(raw: str) -> KnowledgeCardDraft:
    """Parse + validate the LLM distillation output (Art. II contract)."""
    text = raw.strip()
    if text.startswith("```"):
        # Strip fenced code blocks.
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    text = _repair_escapes(text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DistillError(f"distillation is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise DistillError("distillation JSON must be an object")
    mastery_raw = data.get("mastery_level", "")
    try:
        mastery = MasteryLevel.from_label(str(mastery_raw))
    except ValueError as exc:
        raise DistillError(str(exc)) from exc
    try:
        return KnowledgeCardDraft(
            title=str(data["title"]),
            tags=list(data["tags"]),
            document=str(data["document"]),
            mastery_level=mastery,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise DistillError(f"invalid card draft: {exc}") from exc


__all__ = ["LLMClient", "StreamingLLMClient", "OpenAICompatibleClient", "DistillMeta"]
