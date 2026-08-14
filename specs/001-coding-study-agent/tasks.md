---
description: "Task list for feature implementation"
---

# Tasks: 编程学习伴读 Agent

**Input**: Design documents from `/specs/001-coding-study-agent/`

**Prerequisites**: [plan.md](./plan.md) (required), [spec.md](./spec.md) (required), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: Constitution Article II mandates TDD as **NON-NEGOTIABLE**. Test tasks are therefore included and MUST be written and FAIL before the corresponding implementation (Red-Green-Refactor).

**Organization**: Tasks grouped by user story (P1→P2→P3) for independent implementation/testing. References: [plan.md Project Structure](./plan.md) for exact paths.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story (US1–US4)
- Exact file paths included in every task

## Path Conventions

Single project (library + CLI): `src/study_agent/`, `tests/`, `prompts/` at repository root (per [plan.md](./plan.md)).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [X] T001 Create project structure per [plan.md](./plan.md): `src/study_agent/{llm,memory,orchestrator}/`, `prompts/`, `tests/{unit,integration,contract,fixtures}/`
- [X] T002 Initialize Python project: create `pyproject.toml` with deps `openai`, `faiss-cpu`, `pydantic[v2]`, `python-dotenv`; dev deps `pytest`, `pytest-mock`, `pytest-cov`, `mypy`, `ruff`
- [X] T003 [P] Configure linting/formatting/type-check: `ruff` + `mypy --strict` + `pytest --cov-fail-under=80` in `pyproject.toml` (Constitution Art. I/II)
- [X] T004 [P] Implement settings module `src/study_agent/config.py` (Pydantic BaseSettings: `llm_base_url`, `llm_model`, `embedding_model`, `N=20`, `top_k`, `data_dir`) per [research.md R3](./research.md)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T005 Create schemas `src/study_agent/schemas.py`: `ChatMessage`, `Message`, `MasteryLevel`(enum), `KnowledgeCard`, `KnowledgeCardDraft`, `RetrievedMemory`, `TokenUsage`, `AgentResponse` per [data-model.md E1–E6](./data-model.md)
- [X] T006 [P] Implement `LLMClient` Protocol + `OpenAICompatibleClient` in `src/study_agent/llm/client.py` per [contracts/llm-client.md](./contracts/llm-client.md)
- [X] T007 [P] Implement `EmbeddingClient` Protocol + `OpenAICompatibleEmbeddings` in `src/study_agent/llm/embeddings.py` per [contracts/embedding-client.md](./contracts/embedding-client.md)
- [X] T008 [P] Create test doubles `tests/fixtures/doubles.py`: `HashingEmbeddings` (deterministic) + `RecordReplayLLMClient` (reads `tests/fixtures/`) for CI without live API (Art. II)
- [X] T009 [P] Create versioned prompt artifacts `prompts/role.md` and `prompts/distillation.md` with `<!-- version -->` headers per [plan.md](./plan.md) and [institutions.md §六](../../institutions.md) (Art. I Prompt 制品化)
- [X] T010 [P] Create error types `src/study_agent/errors.py`: `LLMClientError`, `EmbeddingClientError`, `MemoryStoreError`, `DistillError`, `AssemblerError` (Art. III 优雅降级)

**Checkpoint**: Foundation ready — Protocol clients, schemas, test doubles, prompt artifacts, and errors in place. User story implementation can now begin.

---

## Phase 3: User Story 1 - 深度原理问答与上下文回顾 (Priority: P1) 🎯 MVP

**Goal**: 用户提问得到原理级深度讲解，会话内可上下文回顾（[spec.md US1](./spec.md)）

**Independent Test**: 单用户单会话连续 3-5 个相关问题，验证原理讲解 + 短期记忆回顾，无需长期记忆（[quickstart.md 场景1](./quickstart.md)）

### Tests for User Story 1 (TDD — write FIRST, must FAIL)

- [X] T011 [P] [US1] Contract test for `LLMClient` in `tests/contract/test_llm_client.py` (chat/distill signatures, LLMResult shape)
- [X] T012 [P] [US1] Unit test for `PromptAssembler` ordering in `tests/unit/test_assembler.py` (last msg always current user input, no `{{}}` residue)
- [X] T013 [P] [US1] Unit test for `ShortTermMemory` in `tests/unit/test_short_term.py` (maxlen=N truncation, order, clear)
- [X] T014 [P] [US1] Integration test for conversation loop in `tests/integration/test_conversation_loop.py` (mock LLM, no live API; multi-turn coherence)

### Implementation for User Story 1

- [X] T015 [P] [US1] Implement `ShortTermMemory` (`DequeShortTermMemory`, deque maxlen=N) in `src/study_agent/memory/short_term.py`
- [X] T016 [P] [US1] Implement `PromptAssembler` (loads `prompts/role.md`, order: role→memory→question) in `src/study_agent/assembler.py`
- [X] T017 [US1] Implement `ConversationState` dataclass in `src/study_agent/orchestrator/state.py` (user_id, short_term, messages, session_meta)
- [X] T018 [US1] Implement pure-function nodes `assemble`/`generate`/`update_short_term` in `src/study_agent/orchestrator/nodes.py` (depends T016, T006)
- [X] T019 [US1] Implement `conversation_loop` (self-built orchestration, no framework) in `src/study_agent/orchestrator/graph.py`
- [X] T020 [US1] Implement exception→`AgentResponse(degraded|error)` translation in `src/study_agent/orchestrator/graph.py` (Art. III)
- [X] T021 [US1] Implement CLI interaction entry in `src/study_agent/cli.py` (prints structured `AgentResponse`)

**Checkpoint**: US1 fully functional — principle-level Q&A + in-session context recall, independently testable.

---

## Phase 4: User Story 2 - 跨会话个性化教学 (Priority: P2)

**Goal**: 基于长期记忆 RAG 检索，用已掌握概念类比讲解新概念，并甄别无关记忆防幻觉（[spec.md US2](./spec.md)）

**Independent Test**: 预置一张「已掌握」卡片，提问相关新概念，验证类比 + 无关记忆被忽略（[quickstart.md 场景2](./quickstart.md)）

### Tests for User Story 2 (TDD — write FIRST, must FAIL)

- [X] T022 [P] [US2] Contract test for `LongTermMemory` in `tests/contract/test_long_term_memory.py` (add→retrieve hit, tag_filter, user isolation, empty-store returns [])
- [X] T023 [P] [US2] Contract test for `EmbeddingClient` in `tests/contract/test_embedding_client.py` (dimension consistency, equal length, cache hit)
- [X] T024 [P] [US2] Integration test for personalization + retrieval in `tests/integration/test_personalization.py` (HashingEmbeddings, mock LLM)

### Implementation for User Story 2

- [X] T025 [P] [US2] Implement `FaissLongTermMemory` (FAISS index + `data/<user_id>/metadata.json` side-store) in `src/study_agent/memory/long_term.py` per [research.md R2](./research.md)
- [X] T026 [US2] Implement `retrieve` node and wire into `conversation_loop` (between input and assemble) in `src/study_agent/orchestrator/nodes.py` + `graph.py`
- [X] T027 [US2] Add retrieval-result caching keyed by `(query_emb, user_id, top_k, tag_filter)` in `src/study_agent/memory/long_term.py` (Art. IV)
- [X] T028 [US2] Enforce personalization via `mastery_level` from `RetrievedMemory` through `PromptAssembler` rendering in `src/study_agent/assembler.py` (FR-010)

**Checkpoint**: US1 + US2 both work — cross-session personalization and RAG retrieval functional.

---

## Phase 5: User Story 3 - 会话结束知识点归档 (Priority: P3)

**Goal**: 检测结束意图 → 提炼知识点卡片 → 写入长期记忆 → 清空短期记忆（[spec.md US3](./spec.md)）

**Independent Test**: 完整会话后触发结束，验证新增结构正确卡片可被后续检索命中（[quickstart.md 场景3](./quickstart.md)）

### Tests for User Story 3 (TDD — write FIRST, must FAIL)

- [X] T029 [P] [US3] Contract test for `KnowledgeCard` schema in `tests/contract/test_knowledge_card.py` (valid parse, invalid→error, mastery enum)
- [X] T030 [P] [US3] Unit test for end-session intent detection in `tests/unit/test_intent.py` (keyword rules, fuzzy fallback)
- [X] T031 [P] [US3] Integration test for archival flow in `tests/integration/test_archival.py` (distill→write→clear→retrievable; ARCHIVE_FAILED on bad JSON)

### Implementation for User Story 3

- [X] T032 [P] [US3] Implement `detect_end_session(user_input)` (rules-first + LLM fallback) in `src/study_agent/orchestrator/intent.py` per [research.md R4](./research.md)
- [X] T033 [US3] Implement `distill` node (uses `prompts/distillation.md`, validates `KnowledgeCardDraft` via Pydantic) in `src/study_agent/orchestrator/nodes.py`
- [X] T034 [US3] Implement `archive` node (embed document→FAISS add, metadata→JSON, assign card_id, clear short-term) in `src/study_agent/orchestrator/nodes.py`
- [X] T035 [US3] Implement `session_end` flow + session state machine (ACTIVE→ARCHIVING→ENDED/ARCHIVE_FAILED) in `src/study_agent/orchestrator/graph.py` (per [data-model.md E2](./data-model.md))

**Checkpoint**: All memory subsystems complete — short-term, long-term RAG, archival all functional.

---

## Phase 6: User Story 4 - 查漏补缺与防幻觉 (Priority: P3)

**Goal**: 识别用户认知偏差温和引导；检索记忆形似实不相关时果断忽略；不确定时坦白（[spec.md US4](./spec.md)）

**Independent Test**: 构造含认知错误的用户表述，验证定位+引导；注入无关记忆验证被忽略（[quickstart.md 场景2降级+场景4](./quickstart.md)）

### Tests for User Story 4 (TDD — write FIRST, must FAIL)

- [X] T036 [P] [US4] Integration test for hallucination guard in `tests/integration/test_memory_discrimination.py` (irrelevant retrieved memory ignored, warnings emitted, status=ok)

### Implementation for User Story 4

- [X] T037 [US4] Enforce memory discrimination (FR-013) — irrelevant retrieved items dropped/warned before assembly in `src/study_agent/orchestrator/nodes.py`
- [X] T038 [US4] Strengthen `prompts/role.md` Guidelines (查漏补缺/个性化类比/知诚一致) and verify assembler injects them in `src/study_agent/assembler.py` (Art. I versioned prompt change)

**Checkpoint**: Pedagogical quality + anti-hallucination guards in place across all stories.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Improvements affecting multiple user stories

- [X] T039 [P] Add streaming support (first-token < 800ms target) to `OpenAICompatibleClient` + CLI in `src/study_agent/llm/client.py`, `src/study_agent/cli.py` (Art. IV)
- [X] T040 Add token budget accounting via `TokenUsage` in `AgentResponse` across loop in `src/study_agent/orchestrator/graph.py` (Art. IV)
- [X] T041 [P] Write project README in `README.md` (setup, config, run, test) referencing [quickstart.md](./quickstart.md)
- [X] T042 Run [quickstart.md](./quickstart.md) validation scenarios 1–4 end-to-end
- [X] T043 Verify coverage gate `pytest --cov=src/study_agent --cov-fail-under=80` passes (Art. II)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — start immediately.
- **Foundational (Phase 2)**: Depends on Phase 1 — BLOCKS all user stories.
- **User Stories (Phase 3–6)**: All depend on Phase 2 completion.
  - US1 is the MVP backbone (conversation loop) — US2/US3/US4 extend it.
  - Recommended order: US1 → US2 → US3 → US4 (priority order).
- **Polish (Phase 7)**: Depends on all desired user stories complete.

### User Story Dependencies

- **US1 (P1)**: Starts after Phase 2. No other-story dependencies. **MVP.**
- **US2 (P2)**: Starts after Phase 2. Integrates with US1's `conversation_loop` (adds `retrieve` node) but independently testable with pre-seeded memory.
- **US3 (P3)**: Starts after Phase 2. Integrates with US1's loop (session_end branch) and US2's `LongTermMemory` (writes cards). Independently testable via archival flow.
- **US4 (P3)**: Starts after Phase 2. Builds on US2's retrieval output; mostly prompt/guardrail work. Independently testable.

### Within Each User Story

- Tests MUST be written and FAIL before implementation (TDD, Art. II).
- Schemas/models before services; nodes before orchestration graph; core before integration.
- Story fully tested before moving to next priority.

### Parallel Opportunities

- Phase 1: T003, T004 parallel. Phase 2: T006, T007, T008, T009, T010 parallel.
- Within US1: tests T011–T014 parallel; impl T015, T016 parallel.
- Within US2: tests T022–T024 parallel; impl T025 standalone-parallelizable.
- Within US3: tests T029–T031 parallel; impl T032 parallelizable.
- Different user stories can be parallelized across developers after Phase 2 (mind the loop-integration points noted above).

---

## Parallel Example: User Story 1

```bash
# Launch all tests for User Story 1 together:
Task: "Contract test LLMClient in tests/contract/test_llm_client.py"
Task: "Unit test PromptAssembler in tests/unit/test_assembler.py"
Task: "Unit test ShortTermMemory in tests/unit/test_short_term.py"
Task: "Integration test conversation loop in tests/integration/test_conversation_loop.py"

# Launch independent models together:
Task: "ShortTermMemory in src/study_agent/memory/short_term.py"
Task: "PromptAssembler in src/study_agent/assembler.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (CRITICAL — blocks all stories)
3. Complete Phase 3: User Story 1 (conversation loop + short-term memory + deep-principle Q&A)
4. **STOP and VALIDATE**: Test US1 independently (quickstart scenario 1)
5. Demo/deploy if ready

### Incremental Delivery

1. Setup + Foundational → Foundation ready
2. + US1 → MVP (deep-principle Q&A with in-session recall)
3. + US2 → Cross-session personalization (RAG retrieval)
4. + US3 → Knowledge card archival (long-term memory grows)
5. + US4 → Gap-detection + anti-hallucination polish
6. Polish (streaming, token budget, docs, coverage)

### Parallel Team Strategy

1. Team completes Setup + Foundational together.
2. After Foundational:
   - Dev A: US1 (loop) — must land first as others integrate into it
   - Dev B: US2 (long-term memory + retrieval) — integrates once US1 loop exists
   - Dev C: US3 (archival) — integrates once US2 store exists
   - US4 can be picked up once US2 retrieval is available

---

## Notes

- [P] tasks = different files, no dependencies on incomplete tasks.
- [Story] label maps task to a user story for traceability.
- Every story is independently completable and testable.
- Verify tests FAIL before implementing (TDD, Constitution Art. II NON-NEGOTIABLE).
- Commit after each task or logical group; no direct commits to `main` (Art. I).
- Stop at any checkpoint to validate a story independently.
