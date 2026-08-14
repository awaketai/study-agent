"""Pydantic schemas — the typed data contract for the whole agent.

Constitution Art. I (strict typing) and Art. II (contract validation). Every
public entity lives here so the LLM boundary, memory stores, and orchestrator
share one source of truth. See ``data-model.md`` (E1–E6) for the spec.
"""

from __future__ import annotations

from collections import deque
from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator


def _utcnow() -> datetime:
    """Return current UTC time (isolated for testability)."""
    return datetime.now(UTC)


class Role(StrEnum):
    """Chat message roles used in short-term history."""

    USER = "user"
    ASSISTANT = "assistant"


class ChatRole(StrEnum):
    """Full chat roles (system prompts are injected by the assembler)."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class ChatMessage(BaseModel):
    """A single message in the assembled prompt sent to the LLM."""

    role: ChatRole
    content: str = Field(min_length=1)


class MasteryLevel(StrEnum):
    """Mastery classification (spec FR-007)."""

    MASTERED = "已掌握"
    NEEDS_WORK = "有待加强"
    MISCONCEPTION = "存在误区"

    @classmethod
    def from_label(cls, label: str) -> MasteryLevel:
        """Map a free-form LLM label to the enum; raise on unknown."""
        for member in cls:
            if member.value == label or member.name.lower() == label.lower():
                return member
        # Common English synonyms for robustness.
        synonyms: dict[str, MasteryLevel] = {
            "mastered": cls.MASTERED,
            "needs_work": cls.NEEDS_WORK,
            "needs work": cls.NEEDS_WORK,
            "misconception": cls.MISCONCEPTION,
        }
        key = label.strip().lower()
        if key in synonyms:
            return synonyms[key]
        raise ValueError(f"Unknown mastery_level: {label!r}")


class Message(BaseModel):
    """One turn in short-term memory (spec E1)."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    role: Role
    content: str = Field(min_length=1)
    timestamp: datetime = Field(default_factory=_utcnow)


class TokenUsage(BaseModel):
    """Token accounting for a single turn (Constitution Art. IV)."""

    prompt_tokens: int = Field(ge=0, default=0)
    completion_tokens: int = Field(ge=0, default=0)

    @property
    def total(self) -> int:
        """Total tokens for this turn."""
        return self.prompt_tokens + self.completion_tokens


class LLMResult(BaseModel):
    """Result of a single LLM chat call."""

    content: str
    usage: TokenUsage = Field(default_factory=TokenUsage)
    finish_reason: str = "stop"


class KnowledgeCardDraft(BaseModel):
    """What the LLM distillation MUST produce (spec E3, contract)."""

    title: str = Field(min_length=1)
    tags: list[str] = Field(min_length=1)
    document: str = Field(min_length=1)
    mastery_level: MasteryLevel

    @field_validator("tags")
    @classmethod
    def _tags_non_empty(cls, v: list[str]) -> list[str]:
        cleaned = [t.strip() for t in v if t and t.strip()]
        if not cleaned:
            raise ValueError("tags must contain at least one non-empty value")
        return cleaned


class KnowledgeCardMetadata(BaseModel):
    """Metadata persisted alongside the vector (spec E3, research R2)."""

    title: str
    tags: list[str]
    start_time: datetime
    end_time: datetime
    mastery_level: MasteryLevel
    user_id: str

    @field_validator("end_time")
    @classmethod
    def _end_after_start(cls, end: datetime, info: ValidationInfo) -> datetime:
        start = info.data.get("start_time")
        if start is not None and end < start:
            raise ValueError("end_time must be >= start_time")
        return end


class KnowledgeCard(BaseModel):
    """A full knowledge card: the persisted vector text + metadata + id."""

    card_id: int
    document: str
    metadata: KnowledgeCardMetadata


class RetrievedMemory(BaseModel):
    """A read-only projection of a card returned by RAG retrieval (spec E5)."""

    card_id: int
    document: str
    mastery_level: MasteryLevel
    tags: list[str]
    score: float = Field(ge=0.0, le=1.0)


class ResponseStatus(StrEnum):
    """AgentResponse status (Constitution Art. III, spec E6)."""

    OK = "ok"
    DEGRADED = "degraded"
    ERROR = "error"


class SessionState(StrEnum):
    """Conversation session lifecycle (spec E2)."""

    ACTIVE = "ACTIVE"
    ARCHIVING = "ARCHIVING"
    ENDED = "ENDED"
    ARCHIVE_FAILED = "ARCHIVE_FAILED"


class AgentResponse(BaseModel):
    """Unified response envelope for every agent interaction (spec E6).

    Constitution Art. III: all interactions return this; failures degrade
    rather than crash.
    """

    content: str = Field(min_length=1)
    status: ResponseStatus = ResponseStatus.OK
    session_state: SessionState | None = None
    usage: TokenUsage | None = None
    warnings: list[str] = Field(default_factory=list)


# --- Helpers for short-term memory (avoids leaking deque type into API) ---


def new_message_history(window: int) -> deque[Message]:
    """Create a bounded deque for short-term message history."""
    return deque[Message](maxlen=window)
