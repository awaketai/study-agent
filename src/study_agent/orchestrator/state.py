"""Conversation state (spec E2) passed through the orchestration loop.

Constitution Art. V: a plain dataclass — explicit, typed, framework-free.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from study_agent.memory.short_term import DequeShortTermMemory, ShortTermMemory
from study_agent.schemas import RetrievedMemory, SessionState


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class ConversationState:
    """Mutable per-session state threaded through orchestration nodes."""

    user_id: str
    short_term: ShortTermMemory = field(default_factory=DequeShortTermMemory)
    session_id: str = ""
    start_time: datetime = field(default_factory=_utcnow)
    end_time: datetime | None = None
    state: SessionState = SessionState.ACTIVE
    last_retrieved: list[RetrievedMemory] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @classmethod
    def fresh(
        cls,
        user_id: str,
        *,
        session_id: str = "",
        window: int = 20,
    ) -> ConversationState:
        """Create a new ACTIVE session state."""
        return cls(
            user_id=user_id,
            short_term=DequeShortTermMemory(window=window),
            session_id=session_id or f"s_{user_id}_{int(_utcnow().timestamp())}",
        )

    def close(self) -> None:
        """Mark the session end time (called when archiving begins)."""
        self.end_time = _utcnow()

    def add_warnings(self, items: Sequence[str]) -> None:
        self.warnings.extend(items)


__all__ = ["ConversationState"]
