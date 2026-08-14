"""Unit tests for PromptAssembler (T012): ordering & template rules (FR-014)."""

from __future__ import annotations

from pathlib import Path

import pytest

from study_agent.assembler import PromptAssembler, render_memory
from study_agent.schemas import MasteryLevel, RetrievedMemory

REPO_ROOT = Path(__file__).resolve().parents[2]
ROLE_PATH = REPO_ROOT / "prompts" / "role.md"


def _mem(
    document: str, mastery: MasteryLevel = MasteryLevel.MASTERED, score: float = 0.9
) -> RetrievedMemory:
    return RetrievedMemory(
        card_id=1, document=document, mastery_level=mastery, tags=["go"], score=score
    )


def test_last_message_is_always_current_user_input() -> None:
    asm = PromptAssembler()
    msgs = asm.assemble("什么是 GMP？", [_mem("旧记忆")])
    assert msgs[-1].role.value == "user"
    assert msgs[-1].content == "什么是 GMP？"


def test_first_message_is_system_role() -> None:
    asm = PromptAssembler()
    msgs = asm.assemble("q", [])
    assert msgs[0].role.value == "system"


def test_no_placeholder_residue_when_memory_present() -> None:
    asm = PromptAssembler()
    msgs = asm.assemble("q", [_mem("doc")])
    rendered = msgs[0].content
    assert "{{long_term_memory_documents}}" not in rendered
    assert "{{user_input}}" not in rendered


def test_empty_memory_renders_placeholder_note() -> None:
    assert "无相关历史" in render_memory([])


def test_memory_rendering_includes_mastery_and_tags() -> None:
    out = render_memory([_mem("Go channel 原理", MasteryLevel.NEEDS_WORK)])
    assert "有待加强" in out
    assert "go" in out
    assert "Go channel 原理" in out


def test_history_is_inserted_between_system_and_question() -> None:
    from study_agent.schemas import Message, Role

    asm = PromptAssembler()
    history = [
        Message(role=Role.USER, content="之前的问"),
        Message(role=Role.ASSISTANT, content="之前的答"),
    ]
    msgs = asm.assemble("新问题", [], history=history)
    # system ... history ... last=user question
    assert msgs[0].role.value == "system"
    assert msgs[-1].content == "新问题"
    middle_roles = [m.role.value for m in msgs[1:-1]]
    assert middle_roles == ["user", "assistant"]


def test_missing_template_raises_assembler_error(tmp_path: Path) -> None:
    from study_agent.errors import AssemblerError

    with pytest.raises(AssemblerError):
        PromptAssembler(role_template_path=tmp_path / "nope.md")
