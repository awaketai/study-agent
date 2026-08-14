"""Short-term memory: bounded recent conversation history (spec E1, FR-001).

In-memory ``deque`` with ``maxlen=N``. Cleared at session end (FR-002).
"""

from __future__ import annotations

from collections import deque
from typing import Protocol, runtime_checkable

from study_agent.schemas import Message, Role


@runtime_checkable
class ShortTermMemory(Protocol):
    """Contract: appendable, bounded, clearable conversation history."""

    def append(self, message: Message) -> None: ...

    def history(self) -> list[Message]: ...

    def clear(self) -> None: ...

    def __len__(self) -> int: ...


class DequeShortTermMemory:
    """Default short-term memory backed by ``deque(maxlen=N)``."""

    def __init__(self, window: int = 20) -> None:
        if window < 1:
            raise ValueError("window must be >= 1")
        self._messages: deque[Message] = deque(maxlen=window)

    def append(self, message: Message) -> None:
        self._messages.append(message)

    def history(self) -> list[Message]:
        return list(self._messages)

    def clear(self) -> None:
        self._messages.clear()

    def __len__(self) -> int:
        return len(self._messages)

    @property
    def window(self) -> int:
        """Configured max window (N)."""
        cap = self._messages.maxlen
        return cap if cap is not None else 0


def user_turn(content: str) -> Message:
    """Convenience: build a user-role :class:`Message`."""
    return Message(role=Role.USER, content=content)


def assistant_turn(content: str) -> Message:
    """Convenience: build an assistant-role :class:`Message`."""
    return Message(role=Role.ASSISTANT, content=content)


__all__ = [
    "ShortTermMemory",
    "DequeShortTermMemory",
    "user_turn",
    "assistant_turn",
]
