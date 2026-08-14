"""Prompt assembler (spec FR-014, Constitution Art. I prompt-as-artifact).

Strict order: Role(system) → history(system/user/assistant) → current user
question LAST (recency focus). Templates are versioned files, not inline
strings.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from study_agent.errors import AssemblerError
from study_agent.schemas import ChatMessage, ChatRole, Message, RetrievedMemory

# Default artifact location (Constitution Art. I: prompts are first-class files).
_DEFAULT_ROLE_PATH = Path(__file__).resolve().parent.parent.parent / "prompts" / "role.md"

_MEMORY_HEADER = "以下是从向量数据库中检索出的与当前问题相关的历史学习片段。"
_MEMORY_EMPTY_NOTE = "（本次无相关历史学习记忆）"


def render_memory(memories: Sequence[RetrievedMemory]) -> str:
    """Render retrieved memories into the long-term-memory prompt slot."""
    if not memories:
        return _MEMORY_EMPTY_NOTE
    lines: list[str] = []
    for mem in memories:
        mastery = mem.mastery_level.value
        tags = ",".join(mem.tags)
        lines.append(
            f"- [掌握程度: {mastery}] [标签: {tags}] {mem.document}"
        )
    return "\n".join(lines)


class PromptAssembler:
    """Assembles the message list sent to the LLM in fixed order."""

    def __init__(self, role_template_path: Path | str | None = None) -> None:
        path = Path(role_template_path) if role_template_path else _DEFAULT_ROLE_PATH
        if not path.is_file():
            raise AssemblerError(f"role template not found: {path}")
        self._role_template = path.read_text(encoding="utf-8")

    def assemble(
        self,
        user_input: str,
        retrieved: Sequence[RetrievedMemory],
        history: Sequence[Message] | None = None,
    ) -> list[ChatMessage]:
        """Return messages ordered role → (history) → current question last."""
        if "{{long_term_memory_documents}}" not in self._role_template:
            raise AssemblerError("role template missing {{long_term_memory_documents}} slot")
        rendered = self._role_template.replace(
            "{{long_term_memory_documents}}", render_memory(retrieved)
        )
        if "{{user_input}}" in rendered:
            rendered = rendered.replace("{{user_input}}", user_input)

        messages: list[ChatMessage] = [ChatMessage(role=ChatRole.SYSTEM, content=rendered)]
        for msg in history or []:
            messages.append(
                ChatMessage(
                    role=ChatRole(msg.role.value),
                    content=msg.content,
                )
            )
        # FR-014: current question ALWAYS last (recency focus).
        messages.append(ChatMessage(role=ChatRole.USER, content=user_input))
        return messages

    @property
    def role_template(self) -> str:
        """The loaded role template text (for inspection/testing)."""
        return self._role_template


__all__ = ["PromptAssembler", "render_memory"]
