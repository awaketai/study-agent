# Phase 0 Research: 编程学习伴读 Agent

**Date**: 2026-08-14
**Status**: All `NEEDS CLARIFICATION` resolved

本文档解决 [plan.md](./plan.md) Technical Context 中列出的 4 个待定项，并记录每项的决策、理由与被否决的替代方案。所有决策须满足宪法（[constitution.md](../../.specify/memory/constitution.md)）。

---

## R1. 嵌入模型（Embedding Model）

**Decision**：复用 LLM 供应商的 embeddings 接口（OpenAI 协议 `/v1/embeddings`），默认维度由所选模型决定，作为配置项。

**Rationale**：
- 已选定 LLM 走 OpenAI 协议，供应商通常同源提供 embeddings，省去额外依赖与运维成本。
- 嵌入与对话出自同一供应商，便于统一鉴权、计费、可用性管理。
- 通过 `EmbeddingClient` Protocol 接口封装（见 [contracts/embedding-client.md](./contracts/embedding-client.md)），未来可无痛替换为本地模型。

**Alternatives considered**：
- 本地 `sentence-transformers`（如 `bge-small`）：优点是离线、免费、确定性更好（利于测试）；缺点是引入较重的 PyTorch 依赖、首启下载模型、MVP 阶段增加复杂度。→ 记为 Roadmap 候选（离线/隐私场景）。
- 自训模型：明显过度，否决。

**对宪法影响**：无新增依赖负担；接口解耦满足 Art. I。

---

## R2. FAISS 元数据旁路存储（Metadata Side-Store）

**Decision**：使用**本地 JSON 文件**作为元数据旁路存储，按 `user_id` 分文件；FAISS 仅存向量与对应的整数 `id`。

**Rationale**：
- FAISS 原生只做向量近邻检索，不存储业务 metadata。知识点卡片需要 `title / tags / start_time / end_time / mastery_level` 等元数据（见 spec FR-006），必须旁路存储。
- MVP 单用户、低写入量（每次会话结束写一张卡），JSON 文件足够简单、零额外依赖、易调试（满足 Art. V「简单优先」）。
- 数据结构：`dict[int_id, KnowledgeCardMetadata]`，序列化为 `data/<user_id>/metadata.json`；FAISS 索引存 `data/<user_id>/index.faiss`。`int_id` 由全局自增计数器分配，与向量行号一一对应。

**Alternatives considered**：
- SQLite：更适合多用户、并发写、查询过滤；MVP 阶段过度，且 tags 过滤可直接在内存对元数据做。→ 记为多用户阶段的迁移目标。
- FAISS `IndexIDMap` + 内存 dict（不落盘）：进程重启即丢失，违反长期记忆「跨会话持久化」（spec FR-003）。否决。

**对宪法影响**：JSON 文件作为持久化，满足 FR-003；无框架引入，满足 Art. V。

---

## R3. 短期记忆轮数 N

**Decision**：默认 `N = 20`（最近 20 轮 user+assistant 消息），作为 `config.py` 配置项可调。

**Rationale**：
- 学习伴读场景下，单主题深度追问通常在数轮到十几轮；20 轮足以覆盖「刚才那句什么意思」「再举个例子」等回顾（spec FR-001）。
- 用 `collections.deque(maxlen=N)` 实现，超出自动丢弃最旧消息，满足 Art. IV token 成本控制（避免上下文无限增长）。
- 配置化便于按模型上下文窗口与成本预算调整，避免硬编码。

**Alternatives considered**：
- 按 token 数截断（而非轮数）：更精确但实现复杂；MVP 用轮数近似，记为 Roadmap（Art. IV 精细化预算）。
- 全量保留：违反 token 预算与「会话结束清空」语义。否决。

**对宪法影响**：N 可调 + 上限截断，满足 Art. IV 成本纪律。

---

## R4. 会话结束意图识别（End-Session Intent）

**Decision**：采用**规则优先 + LLM 兜底**的两段式。
1. 规则层：维护结束关键词集合（如「结束 / 今天就学到这里 / 退出 / done / exit / bye」），命中即判为结束。
2. 兜底层：规则未命中但置信度低时（可选），调用一次轻量 LLM 分类判断是否为结束意图。

**Rationale**：
- 结束意图是低频但高价值事件（触发归档，spec FR-015），规则层零成本、确定性、可单测（满足 Art. II 单元测试）。
- 用户表达多样（如「我先去忙了」），纯规则会漏判；保留 LLM 兜底路径，但默认 MVP 可仅启用规则层以避免每轮额外调用。
- 意图识别封装为 `intent.py` 纯函数 `detect_end_session(user_input) -> bool`，规则可独立测试；LLM 兜底走 `LLMClient` 接口，便于 mock。

**Alternatives considered**：
- 纯 LLM 判定：每轮多一次调用，增加延迟与成本（Art. IV），且引入非确定性，CI 难回放。否决作为默认。
- 仅规则：简单但召回不足，用户体验差。作为兜底的补充。

**对宪法影响**：纯函数 + 注入式 LLM，满足 Art. I 解耦与 Art. II 可测；规则优先避免无谓调用，满足 Art. IV。

---

## R5. 编排框架选型（复杂度对照，Art. V 记录）

**Decision**：采用**自研薄编排层**（loop + 纯函数节点 + State dataclass），不引入 LangGraph。

**Rationale**：
- 本 Agent 工作流为「线性对话循环（5 步）+ 一个结束归档分支」，状态机复杂度低，手写编排清晰可控。
- 自研层依赖最少、mypy strict 最干净、mock 面最小，契合 Art. II「无 live API」与 Art. I「核心可独立测试」。
- 节点设计为纯函数（`retrieve / assemble / generate / update_short_term / distill / archive`），状态由 `ConversationState` dataclass 显式传递，未来迁到 LangGraph 只需替换 `graph.py`。

**Alternatives considered**：
- LangGraph：条件边/checkpoint/流式开箱即用，Roadmap（工具调用、主动复习）扩展时收益大；但 MVP 过剩，绑定 LangChain 生态。→ 记入 Roadmap，待工作流复杂化后评估迁移。

**对宪法影响**：明确对照更简单方案并记录理由，满足 Art. V。

---

## 汇总：NEEDS CLARIFICATION 清零状态

| 编号 | 主题 | 决策 | 状态 |
| :--- | :--- | :--- | :--- |
| R1 | 嵌入模型 | 复用 LLM 供应商 embeddings 接口（Protocol 封装） | ✅ resolved |
| R2 | FAISS 元数据 | 本地 JSON 旁路存储，按 user_id 分文件 | ✅ resolved |
| R3 | 短期记忆 N | 默认 N=20，配置可调，deque 实现 | ✅ resolved |
| R4 | 结束意图识别 | 规则优先 + LLM 兜底（纯函数封装） | ✅ resolved |
| R5 | 编排框架 | 自研薄编排层（Art. V 对照记录） | ✅ resolved |

所有 `NEEDS CLARIFICATION` 已解决，可进入 Phase 1 设计。
