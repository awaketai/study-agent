# Implementation Plan: 编程学习伴读 Agent

**Branch**: `001-coding-study-agent` | **Date**: 2026-08-14 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-coding-study-agent/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

构建一个基于 Python 的编程学习伴读 Agent。它是一位资深「编程语言专家」+ 用户专属「私人学习伴读」，通过**双层记忆系统**（短期内存对话上下文 + 长期 RAG 向量检索的学习档案）实现深挖底层原理、个性化类比教学、查漏补缺与防幻觉。

技术路线（经宪法 Article V「简单优先」校验）：Python + 兼容 OpenAI 协议的 LLM（对话与卡片提炼）+ FAISS 向量库 + 自研薄编排层（loop + 纯函数节点 + State dataclass）+ 内存短期记忆 + Pydantic 校验。Roadmap（工具调用、主动复习、多模态）暂不在本计划范围。

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**:
- `openai`（OpenAI 协议兼容客户端，对话 + embeddings）
- `faiss-cpu`（向量检索）
- `pydantic`（schema 校验：知识点卡片、Agent 响应、配置）
- `pytest` + `pytest-mock`（测试，宪法 Article II）
- `mypy`（strict 模式，宪法 Article I）

**Storage**:
- 长期记忆：FAISS 索引（向量）+ 本地元数据旁路存储（JSON 文件，FAISS 原生不存 metadata，详见 [research.md](./research.md)）。
- 短期记忆：进程内存（`collections.deque`），会话结束清空。
- 配置：环境变量 / `.env`（`python-dotenv`）。

**Testing**: pytest（unit / integration / contract 三层）；CI 内 LLM 调用全部走 record/mock fixture，**无 live API**（宪法 Article II）。

**Target Platform**: 跨平台（开发/本地运行）；MVP 为单机 CLI。

**Project Type**: library（核心可独立调用）+ CLI（交互入口）。

**Performance Goals**（宪法 Article IV）:
- 首 token 时间（流式）：< 800ms。
- 单步回答端到端：< 15s。
- 多步任务：< 60s 并流式输出进度。
- 向量化/检索结果可缓存。

**Constraints**:
- mypy strict、PEP 8 为 CI 强制门禁。
- Agent 核心逻辑（解析、状态、路由）必须脱离 LLM 可测。
- 失败优雅降级：超时、工具错误、幻觉守卫不得抛未处理异常（宪法 Article III）。

**Scale/Scope**: MVP 单用户；预留多用户记忆隔离的数据结构（`user_id` 字段），但不实现并发/鉴权。

**NEEDS CLARIFICATION（在 [research.md](./research.md) Phase 0 解决）**:
1. 嵌入模型：复用 LLM 供应商 embeddings vs 本地 sentence-transformers。
2. FAISS 元数据旁路存储选型（JSON 文件 vs SQLite）。
3. 短期记忆轮数 N 的默认值。
4. 会话结束意图识别方式（规则 vs LLM 判定）。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| 宪法条款 | 门禁要求 | 本计划满足方式 | 状态 |
| :--- | :--- | :--- | :--- |
| **Art. I** PEP8 / mypy strict | 强制类型 + 风格门禁 | CI 跑 `ruff` + `mypy --strict`；所有公开函数/类带 docstring | ✅ PASS |
| **Art. I** 模块化、核心可独立测 | LLM 调用与业务逻辑解耦 | `LLMClient`/`EmbeddingClient` 为 Protocol 接口；编排节点为纯函数，注入 mock client 即可单测 | ✅ PASS |
| **Art. I** Prompt 制品化 | 模板为 versioned artifact，非内联字符串 | 模板置于 `prompts/` 目录，带版本头；`PromptAssembler` 从文件加载 | ✅ PASS |
| **Art. I** Code review / 无直推 main | 分支 + PR | 工作在 `001-coding-study-agent` 分支 | ✅ PASS |
| **Art. II** TDD | 测试先行、批准后实现 | tasks.md 以红-绿-重构组织；本计划只产设计，实现由 `/speckit-implement` 走 TDD | ✅ PASS |
| **Art. II** 无 live API in CI | 录制/回放 LLM | `LLMClient` 可注入 record/replay 实现；集成测试用固定 fixture | ✅ PASS |
| **Art. II** 契约测试 | 工具/schema 契约测 | Knowledge Card schema、LLMClient、Memory 接口均有契约测试（见 [contracts/](./contracts/)） | ✅ PASS |
| **Art. II** 覆盖率 ≥80% | 核心覆盖率门禁 | CI 配置 `--cov-fail-under=80`（`src/`） | ✅ PASS |
| **Art. III** 一致响应契约 | 统一结构化响应/错误/流式 | 定义 `AgentResponse` 契约（见 [contracts/agent-response.md](./contracts/agent-response.md)） | ✅ PASS |
| **Art. III** 优雅降级 | 超时/错误/幻觉守卫 | 编排层捕获 LLM/检索异常，产出降级 `AgentResponse` | ✅ PASS |
| **Art. IV** 性能/成本预算 | 延迟与 token 预算 | 流式 + 检索缓存；token 预算预留（MVP 记账，超限优雅提示） | ✅ PASS |
| **Art. IV** 缓存 | 检索/上下文缓存 | 向量化结果缓存（同输入命中）；检索结果按 `(query_emb, user_id, top_k)` 缓存 | ✅ PASS |
| **Art. V** 复杂度须对照简单方案 | 引入框架须有理由 | 编排层选**自研薄层**而非 LangGraph，理由见 [research.md](./research.md) 与下方 Complexity Tracking | ✅ PASS |

> Pre-Phase-0 门禁：全部 PASS，无违规需豁免。Phase 1 设计完成后将在此处再次复核。

## Project Structure

### Documentation (this feature)

```text
specs/001-coding-study-agent/
├── plan.md              # 本文件
├── research.md          # Phase 0：选型决策与 NEEDS CLARIFICATION 解决
├── data-model.md        # Phase 1：实体与数据模型
├── quickstart.md        # Phase 1：端到端验证指南
├── contracts/           # Phase 1：接口契约
│   ├── llm-client.md
│   ├── embedding-client.md
│   ├── memory-stores.md
│   ├── prompt-assembler.md
│   ├── agent-response.md
│   └── knowledge-card.md
├── checklists/
│   └── requirements.md  # /speckit-specify 产出
└── tasks.md             # /speckit-tasks 产出（本命令不创建）
```

### Source Code (repository root)

```text
src/study_agent/
├── __init__.py
├── config.py                 # Settings（Pydantic BaseSettings）：endpoint/model/N/top_k
├── schemas.py                # Pydantic 模型：Message, KnowledgeCard, MasteryLevel, AgentResponse, RetrievedMemory
├── llm/
│   ├── __init__.py
│   ├── client.py             # LLMClient Protocol + OpenAICompatibleClient（对话/提炼）
│   └── embeddings.py         # EmbeddingClient Protocol + 实现（向量化）
├── memory/
│   ├── __init__.py
│   ├── short_term.py         # ShortTermMemory：deque(maxlen=N)，会话级
│   └── long_term.py          # LongTermMemory：FAISS 索引 + 元数据旁路存储；RAG 检索/写入
├── prompts/                  # versioned prompt 制品（宪法 Art. I），文件即制品
│   ├── role.md               # 角色 + 核心目标 + 行为准则（对话用）
│   └── distillation.md       # 知识点卡片提炼模板（归档用）
├── orchestrator/
│   ├── __init__.py
│   ├── state.py              # ConversationState dataclass（user_id, short_term, last_retrieval...）
│   ├── nodes.py              # 纯函数节点：retrieve / assemble / generate / update_short_term / distill / archive
│   ├── intent.py             # 会话结束意图识别（规则优先，可回退 LLM）
│   └── graph.py              # 自研编排：conversation_loop + session_end 流程（无外部框架）
├── assembler.py              # PromptAssembler：角色 → 记忆 → 问题 顺序组装
└── cli.py                    # CLI 交互入口（结构化 AgentResponse）

tests/
├── unit/                     # 解析、状态机、意图识别、assembler 顺序、schema 校验
├── integration/              # 编排工作流（mock LLM/嵌入，无 live API）
├── contract/                 # LLMClient/EmbeddingClient/Memory/KnowledgeCard 契约
└── fixtures/                 # 录制的 LLM/embedding 响应（replay）

prompts/ -> 见 src/study_agent/prompts（制品目录，亦可独立于包外）
```

**Structure Decision**：采用「单一项目（library + CLI）」结构。核心逻辑置于 `src/study_agent/` 包内，按职责切分为 `llm/`、`memory/`、`orchestrator/`、`prompts/`，满足宪法 Art. I 模块化与可独立测试要求。编排层为自研薄层（`orchestrator/graph.py`），不引入 LangGraph。Prompt 模板作为独立文件制品（`prompts/*.md`），由 `PromptAssembler` 加载。

## Complexity Tracking

> 本计划无宪法违规需豁免。仅记录「编排框架」选型的复杂度决策，证明引入自研薄层而非框架的合理性（满足 Art. V 的对照要求）。

| 候选 | 为何不选 / 为何选 | 结论 |
| :--- | :--- | :--- |
| LangGraph（状态机/条件边/checkpoint） | MVP 工作流为「线性对话循环 + 一个结束分支」，框架能力过剩；引入会绑定 LangChain 生态，mypy strict 与 mock 面变大 | ❌ 暂不引入，记入 Roadmap |
| **自研薄编排层**（loop + 纯函数节点 + State） | 工作流简单可手写；依赖最少；mypy strict/单测最干净；节点为纯函数满足 Art. I 解耦，未来可替换 | ✅ 采用 |

> 设计后复核（Phase 1 完成）：Constitution Check 仍全部 PASS，无新增违规。
