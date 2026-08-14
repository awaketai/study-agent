"""Integration test for US2: personalization + RAG retrieval (T024).

Pre-seeds a MASTERED card and verifies the agent surfaces it via retrieval and
that the assembled prompt carries the mastery level for analogy.
"""

from __future__ import annotations

from datetime import UTC, datetime

from study_agent.assembler import PromptAssembler
from study_agent.memory.long_term import FaissLongTermMemory
from study_agent.orchestrator.graph import StudyAgent
from study_agent.orchestrator.state import ConversationState
from study_agent.schemas import (
    KnowledgeCard,
    KnowledgeCardMetadata,
    MasteryLevel,
    ResponseStatus,
)
from tests.fixtures.doubles import HashingEmbeddings, RecordReplayLLMClient


def _seed_mastered(mem: FaissLongTermMemory, user_id: str) -> None:
    now = datetime.now(UTC)
    mem.add(
        KnowledgeCard(
            card_id=-1,
            document="MySQL B+ 树 索引 原理",
            metadata=KnowledgeCardMetadata(
                title="MySQL B+树",
                tags=["mysql", "索引"],
                start_time=now,
                end_time=now,
                mastery_level=MasteryLevel.MASTERED,
                user_id=user_id,
            ),
        )
    )


def test_retrieval_surfaces_mastered_card_for_analogy(tmp_path) -> None:
    embeddings = HashingEmbeddings(64)
    long_term = FaissLongTermMemory(embeddings, data_dir=tmp_path)
    _seed_mastered(long_term, "alice")

    captured: dict[str, object] = {}

    def chat(messages: list) -> str:
        # Inspect the system prompt for the seeded memory + mastery.
        sys_msg = messages[0].content
        captured["prompt"] = sys_msg
        return "用 B+ 树类比跳表……"

    agent = StudyAgent(
        llm=RecordReplayLLMClient(chat=chat),  # type: ignore[arg-type]
        embeddings=embeddings,
        long_term=long_term,
        assembler=PromptAssembler(),
        top_k=3,
    )
    state = ConversationState.fresh("alice")
    resp = agent.handle_turn(state, "Redis 跳表 是什么")

    assert resp.status is ResponseStatus.OK
    prompt = str(captured["prompt"])
    # Personalization context (FR-010): the mastered concept is present.
    assert "B+ 树" in prompt or "B+" in prompt
    assert "已掌握" in prompt  # mastery level rendered for analogy


def test_brand_new_user_has_no_memory_but_still_works(tmp_path) -> None:
    embeddings = HashingEmbeddings(64)
    long_term = FaissLongTermMemory(embeddings, data_dir=tmp_path)
    agent = StudyAgent(
        llm=RecordReplayLLMClient(chat=lambda m: "正常讲解 MVCC"),
        embeddings=embeddings,
        long_term=long_term,
        assembler=PromptAssembler(),
    )
    state = ConversationState.fresh("nobody")
    resp = agent.handle_turn(state, "MySQL MVCC 是什么")
    assert resp.status is ResponseStatus.OK
    # No memory for a brand-new user is fine — no error, normal answer.
    assert "正常讲解 MVCC" in resp.content
