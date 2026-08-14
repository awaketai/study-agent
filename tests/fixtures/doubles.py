"""Deterministic test doubles (Constitution Art. II: no live API in CI).

- ``HashingEmbeddings``: stable pseudo-vectors from text hash — zero deps.
- ``RecordReplayLLMClient``: scripted chat/distill responses by input key.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from typing import Protocol

from study_agent.llm.client import DistillMeta
from study_agent.schemas import (
    ChatMessage,
    KnowledgeCardDraft,
    LLMResult,
    MasteryLevel,
    TokenUsage,
)


class _EmbedsLike(Protocol):
    dimension: int

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class HashingEmbeddings:
    """Deterministic embedding via text hashing.

    Two near-identical texts yield near-identical vectors (normalized bag of
    hashed token weights), so retrieval tests are meaningful and stable.
    """

    def __init__(self, dimension: int = 64) -> None:
        self.dimension = dimension

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dimension
            tokens = text.replace("：", " ").replace(":", " ").split()
            for tok in tokens:
                h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
                vec[h % self.dimension] += 1.0
            norm = sum(v * v for v in vec) ** 0.5
            if norm > 0:
                vec = [v / norm for v in vec]
            out.append(vec)
        return out


class RecordReplayLLMClient:
    """Scripted LLM client for deterministic, offline tests.

    Pass ``chat`` (a callable or dict keyed by the last user message) and an
    optional ``distill`` KnowledgeCardDraft to script responses.
    """

    def __init__(
        self,
        chat: Callable[[Sequence[ChatMessage]], str]
        | dict[str, str]
        | None = None,
        *,
        distill: KnowledgeCardDraft | None = None,
        chat_error: Exception | None = None,
    ) -> None:
        self._chat = chat
        self._distill = distill
        self._chat_error = chat_error
        self.chat_calls: list[list[ChatMessage]] = []
        self.distill_calls: list[list[ChatMessage]] = []

    def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        timeout: float | None = None,
    ) -> LLMResult:
        self.chat_calls.append(list(messages))
        if self._chat_error is not None:
            raise self._chat_error
        if self._chat is None:
            content = "(scripted empty reply)"
        elif callable(self._chat):
            content = self._chat(messages)
        else:
            key = self._last_user(messages)
            content = self._chat.get(key, "(no scripted reply)")
        return LLMResult(
            content=content,
            usage=TokenUsage(prompt_tokens=10, completion_tokens=5),
            finish_reason="stop",
        )

    def distill_card(
        self,
        conversation: Sequence[ChatMessage],
        meta: DistillMeta,
    ) -> KnowledgeCardDraft:
        self.distill_calls.append(list(conversation))
        if self._distill is None:
            return KnowledgeCardDraft(
                title="scripted title",
                tags=["test"],
                document="scripted document",
                mastery_level=MasteryLevel.NEEDS_WORK,
            )
        return self._distill

    @staticmethod
    def _last_user(messages: Sequence[ChatMessage]) -> str:
        for msg in reversed(messages):
            if msg.role.value == "user":
                return msg.content
        return ""


def draft_to_json(draft: KnowledgeCardDraft) -> str:
    """Serialize a draft the way the LLM would (for error-path tests)."""
    return json.dumps(
        {
            "title": draft.title,
            "tags": draft.tags,
            "document": draft.document,
            "mastery_level": draft.mastery_level.value,
        },
        ensure_ascii=False,
    )
