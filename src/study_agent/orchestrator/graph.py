"""Self-built orchestration graph (Constitution Art. V: no framework).

Two flows share this module:
- ``handle_turn``: the per-input conversation loop (US1 + US2 retrieval + US4
  memory discrimination).
- ``end_session``: the session-end archival flow (US3).

Constitution Art. III: every failure path maps to an AgentResponse status
rather than escaping as an exception.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from study_agent.assembler import PromptAssembler
from study_agent.errors import (
    AssemblerError,
    DistillError,
    EmbeddingClientError,
    LLMClientError,
    MemoryStoreError,
)
from study_agent.llm.client import DistillMeta, LLMClient
from study_agent.llm.embeddings import EmbeddingClient
from study_agent.orchestrator import nodes
from study_agent.orchestrator.intent import detect_end_session
from study_agent.orchestrator.state import ConversationState
from study_agent.schemas import (
    AgentResponse,
    ChatMessage,
    KnowledgeCard,
    KnowledgeCardDraft,
    Message,
    ResponseStatus,
    RetrievedMemory,
    SessionState,
)


@runtime_checkable
class LongTermMemoryLike(Protocol):
    """Minimal slice of LongTermMemory the graph needs."""

    def add(self, card: KnowledgeCard) -> int: ...

    def retrieve(
        self,
        query: str,
        user_id: str,
        *,
        top_k: int = 5,
        tag_filter: list[str] | None = None,
    ) -> list[RetrievedMemory]: ...


class StudyAgent:
    """The agent: wires clients, memory, assembler into two flows."""

    def __init__(
        self,
        *,
        llm: LLMClient,
        embeddings: EmbeddingClient,
        long_term: LongTermMemoryLike | None,
        assembler: PromptAssembler,
        top_k: int = 5,
    ) -> None:
        self._llm = llm
        self._embeddings = embeddings
        self._long_term = long_term
        self._assembler = assembler
        self._top_k = top_k

    # --- US1 + US2 + US4: per-turn conversation loop ---

    def handle_turn(
        self,
        state: ConversationState,
        user_input: str,
    ) -> AgentResponse:
        """Process one user input end-to-end, returning a unified response."""
        # US3 intent check: a close intent short-circuits to archival.
        if detect_end_session(user_input):
            return self.end_session(state)

        warnings: list[str] = []

        # US2: RAG retrieval (degrades to empty on failure — Art. III).
        retrieved = self._retrieve(state, user_input, warnings)

        # US4: memory discrimination — drop near-zero-relevance noise.
        retrieved = self._discriminate(retrieved, warnings)
        state.last_retrieved = retrieved

        try:
            messages = nodes.assemble(
                self._assembler, user_input, retrieved, state.short_term.history()
            )
        except AssemblerError as exc:
            return self._error_response(state, str(exc), warnings)

        try:
            result = nodes.generate(self._llm, messages)
        except LLMClientError as exc:
            # Total LLM failure with no fallback → error (Art. III).
            return AgentResponse(
                content=f"暂时无法回答，请稍后重试。（{exc}）",
                status=ResponseStatus.ERROR,
                session_state=state.state,
                warnings=warnings,
            )

        nodes.update_short_term(state.short_term, user_input, result.content)
        status = ResponseStatus.DEGRADED if warnings else ResponseStatus.OK
        return nodes.build_response(
            result, warnings=warnings, status=status, session_state=state.state
        )

    def _retrieve(
        self,
        state: ConversationState,
        user_input: str,
        warnings: list[str],
    ) -> list[RetrievedMemory]:
        if self._long_term is None:
            return []
        try:
            return self._long_term.retrieve(
                user_input, state.user_id, top_k=self._top_k
            )
        except (EmbeddingClientError, MemoryStoreError) as exc:
            warnings.append(f"长期记忆检索失败，已忽略历史记忆：{exc}")
            return []

    @staticmethod
    def _discriminate(
        memories: Sequence[RetrievedMemory],
        warnings: list[str],
    ) -> list[RetrievedMemory]:
        """US4 / FR-013: drop memories that are too dissimilar to be relevant."""
        kept = [m for m in memories if m.score >= 0.1]
        ignored = len(memories) - len(kept)
        if ignored:
            warnings.append(f"已忽略 {ignored} 条无关历史记忆（防幻觉）")
        return kept

    # --- US3: session-end archival flow ---

    def end_session(self, state: ConversationState) -> AgentResponse:
        """Archive the session into a knowledge card and clear short-term memory."""
        if state.state in (SessionState.ENDED, SessionState.ARCHIVE_FAILED):
            return AgentResponse(
                content="会话已结束。",
                status=ResponseStatus.OK,
                session_state=state.state,
                warnings=state.warnings,
            )
        state.state = SessionState.ARCHIVING
        state.close()
        history = state.short_term.history()
        if not history:
            state.state = SessionState.ENDED
            state.short_term.clear()
            return AgentResponse(
                content="本次会话内容较少，未生成学习档案。再见！",
                status=ResponseStatus.OK,
                session_state=state.state,
            )

        if self._long_term is None:
            state.state = SessionState.ARCHIVE_FAILED
            return AgentResponse(
                content="未配置长期记忆，无法归档，但短期记忆已清空。",
                status=ResponseStatus.DEGRADED,
                session_state=state.state,
            )

        try:
            meta = DistillMeta(
                user_id=state.user_id,
                start_time=state.start_time,
                end_time=state.end_time or state.start_time,
            )
            chat_messages = _history_to_chat(history)
            draft = self._llm.distill_card(chat_messages, meta)
            card = _build_card(draft, meta)
            self._long_term.add(card)
        except DistillError as exc:
            state.state = SessionState.ARCHIVE_FAILED
            state.short_term.clear()
            return AgentResponse(
                content=f"归档失败，未能生成有效知识点卡片（{exc}）。短期记忆已清空。",
                status=ResponseStatus.DEGRADED,
                session_state=state.state,
            )
        except (LLMClientError, MemoryStoreError, EmbeddingClientError) as exc:
            state.state = SessionState.ARCHIVE_FAILED
            state.short_term.clear()
            return AgentResponse(
                content=f"归档过程中出错（{exc}）。短期记忆已清空。",
                status=ResponseStatus.DEGRADED,
                session_state=state.state,
            )

        state.state = SessionState.ENDED
        state.short_term.clear()
        return AgentResponse(
            content=f"本次学习已归档：{draft.title}（{draft.mastery_level.value}）。再见！",
            status=ResponseStatus.OK,
            session_state=state.state,
        )

    @staticmethod
    def _error_response(
        state: ConversationState,
        message: str,
        warnings: list[str],
    ) -> AgentResponse:
        return AgentResponse(
            content=f"组装提问失败（{message}）。",
            status=ResponseStatus.ERROR,
            session_state=state.state,
            warnings=warnings,
        )


def _history_to_chat(history: Sequence[Message]) -> list[ChatMessage]:
    """Convert short-term Message history to ChatMessage-like objects for distill."""
    from study_agent.schemas import ChatMessage, ChatRole

    return [
        ChatMessage(role=ChatRole(m.role.value), content=m.content) for m in history
    ]


def _build_card(draft: KnowledgeCardDraft, meta: DistillMeta) -> KnowledgeCard:
    """Assemble a persisted KnowledgeCard from a draft + session meta."""
    from study_agent.schemas import KnowledgeCardMetadata

    return KnowledgeCard(
        card_id=-1,  # assigned by the store on add()
        document=draft.document,
        metadata=KnowledgeCardMetadata(
            title=draft.title,
            tags=list(draft.tags),
            start_time=meta.start_time,
            end_time=meta.end_time,
            mastery_level=draft.mastery_level,
            user_id=meta.user_id,
        ),
    )


__all__ = ["StudyAgent", "LongTermMemoryLike"]
