"""Pure-function orchestration nodes (Constitution Art. I: testable in isolation).

Each node takes explicit inputs and returns explicit outputs — no hidden state.
The graph wires them together; nodes themselves never touch the LLM directly
except via the injected :class:`LLMClient`/embedding clients.
"""

from __future__ import annotations

from collections.abc import Sequence

from study_agent.assembler import PromptAssembler
from study_agent.llm.client import LLMClient
from study_agent.memory.short_term import ShortTermMemory, assistant_turn, user_turn
from study_agent.orchestrator.state import ConversationState
from study_agent.schemas import (
    AgentResponse,
    ChatMessage,
    LLMResult,
    Message,
    ResponseStatus,
    RetrievedMemory,
    SessionState,
)


def assemble(
    assembler: PromptAssembler,
    user_input: str,
    retrieved: Sequence[RetrievedMemory],
    history: Sequence[Message],
) -> list[ChatMessage]:
    """Assemble the prompt (role → history → current question)."""
    return assembler.assemble(user_input, retrieved, history)


def generate(llm: LLMClient, messages: list[ChatMessage]) -> LLMResult:
    """Call the LLM (single source of all chat API traffic)."""
    return llm.chat(messages)


def update_short_term(
    memory: ShortTermMemory,
    user_input: str,
    assistant_content: str,
) -> None:
    """Record one (user, assistant) turn into short-term memory."""
    memory.append(user_turn(user_input))
    memory.append(assistant_turn(assistant_content))


def build_response(
    result: LLMResult,
    *,
    warnings: Sequence[str] | None = None,
    status: ResponseStatus = ResponseStatus.OK,
    session_state: SessionState | None = None,
) -> AgentResponse:
    """Construct the unified AgentResponse from an LLM result."""
    return AgentResponse(
        content=result.content,
        status=status,
        session_state=session_state,
        usage=result.usage,
        warnings=list(warnings or []),
    )


def add_turn(state: ConversationState, user_input: str, result: LLMResult) -> None:
    """Convenience: append the turn to short-term memory and fold usage."""
    update_short_term(state.short_term, user_input, result.content)


__all__ = [
    "assemble",
    "generate",
    "update_short_term",
    "build_response",
    "add_turn",
]
