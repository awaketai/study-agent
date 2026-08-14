"""Unit tests for ShortTermMemory (T013): truncation, order, clear (FR-001/002)."""

from __future__ import annotations

from study_agent.memory.short_term import DequeShortTermMemory, assistant_turn, user_turn


def test_append_and_history_preserve_order() -> None:
    mem = DequeShortTermMemory(window=5)
    mem.append(user_turn("a"))
    mem.append(assistant_turn("A"))
    history = mem.history()
    assert [m.content for m in history] == ["a", "A"]
    assert [m.role.value for m in history] == ["user", "assistant"]


def test_window_truncates_oldest() -> None:
    mem = DequeShortTermMemory(window=2)
    mem.append(user_turn("a"))
    mem.append(assistant_turn("A"))
    mem.append(user_turn("b"))  # pushes "a" out
    assert len(mem) == 2
    assert [m.content for m in mem.history()] == ["A", "b"]


def test_clear_empties_memory() -> None:
    mem = DequeShortTermMemory(window=5)
    mem.append(user_turn("a"))
    mem.clear()
    assert len(mem) == 0
    assert mem.history() == []


def test_invalid_window_raises() -> None:
    import pytest

    with pytest.raises(ValueError):
        DequeShortTermMemory(window=0)
