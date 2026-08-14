# Quickstart: 编程学习伴读 Agent

**Purpose**: 端到端验证指南，证明功能可用。仅含可运行场景与预期结果，**不含实现代码**（实现细节属 `tasks.md` 与实现阶段）。引用 [contracts/](./contracts/) 与 [data-model.md](./data-model.md) 而非复制。

**Date**: 2026-08-14

---

## 前置条件

1. **运行环境**：Python 3.11+。
2. **LLM 访问**：一个兼容 OpenAI 协议的 endpoint（`OPENAI_API_BASE` / `OPENAI_API_KEY` / 模型名）。MVP 可用任意 OpenAI 兼容服务。
3. **依赖安装**（命令名以 tasks.md 最终确定为准）：安装 `study_agent` 及运行依赖（`openai`、`faiss-cpu`、`pydantic` 等）。
4. **配置**：`.env` 配置 endpoint、对话模型、嵌入模型、`N=20`、`top_k`（见 [research.md](./research.md)）。
5. **测试模式（无 live API）**：CI 与本地默认用 `HashingEmbeddings` + `RecordReplayLLMClient`（见 [embedding-client.md](./contracts/embedding-client.md)、[llm-client.md](./contracts/llm-client.md)），无需联网。

---

## 场景 1：对话循环（短期记忆 + 深挖原理）

**验证目标**：会话进行中流程（spec FR-001/FR-009/FR-014），短期记忆上下文回顾。

**步骤**：
1. 启动 CLI，开启新会话（指定 `user_id`）。
2. 输入一个底层原理问题，例如：「Go 的 GMP 调度模型是怎么工作的？」
3. 追问上下文相关问题：「能用伪代码说明一下吗？」
4. 再追问回顾：「刚才你说的本地队列是什么意思？」

**预期结果**：
- 每轮返回 `AgentResponse(status="ok")`，`content` 含原理级讲解（机制 > 能跑的代码）。
- 第 3、4 轮回答与本会话上文连贯、不矛盾（短期记忆生效，见 [memory-stores.md ShortTermMemory](./contracts/memory-stores.md)）。
- Prompt 末条恒为当前 user 问题（[prompt-assembler.md](./contracts/prompt-assembler.md)）。

---

## 场景 2：跨会话个性化教学 + RAG 检索

**验证目标**：长期记忆检索与已知概念类比（spec FR-003/FR-004/FR-010），记忆甄别防幻觉（FR-013）。

**步骤**：
1. 预置：向 `user_id=A` 的长期记忆写入一张 `mastery_level=MASTERED` 的卡片（如「MySQL B+ 树」）。可用 `HashingEmbeddings` 保证确定性。
2. 开新会话（`user_id=A`），提问相关新概念：「Redis 跳表是什么？」
3. 另构造一条「形似实不相关」的卡片，验证被忽略。

**预期结果**：
- 回答主动用 B+ 树类比跳表（个性化类比）。
- 无关卡片被甄别忽略，`warnings` 可标注，`status` 仍为 `ok`（防幻觉，[agent-response.md](./contracts/agent-response.md)）。
- 全新用户（无记忆）提问 → 正常作答，不报错（边界场景）。

---

## 场景 3：会话结束归档（知识点卡片）

**验证目标**：结束意图触发归档，卡片结构正确并可被后续检索（spec FR-005/FR-006/FR-007/FR-008/FR-015）。

**步骤**：
1. 进行若干轮问答（场景 1 的对话）。
2. 输入结束意图：「今天就学到这里」。
3. 开新会话（同一 `user_id`），检索相关主题。

**预期结果**：
- 结束后 `AgentResponse.session_state = ENDED`，短期记忆清空。
- `data/<user_id>/metadata.json` 新增一张卡片，含 `title/tags/start_time/end_time/mastery_level`（[knowledge-card.md](./contracts/knowledge-card.md)），`mastery_level` 命中三值之一。
- 新会话语义检索命中该卡片（[memory-stores.md LongTermMemory](./contracts/memory-stores.md)）。
- 模糊结束表达（如「我先去忙了」）按 [research.md R4](./research.md) 规则/兜底判定。

---

## 场景 4：优雅降级（Art. III）

**验证目标**：失败不崩溃，统一转 `AgentResponse`。

**步骤**（注入故障）：
1. 注入抛 `LLMClientError` 的 mock client → 提问。
2. 注入抛 `EmbeddingClientError` 的 mock embeddings → 提问（检索降级）。
3. 让 `distill_card` 返回非法 JSON → 结束归档。

**预期结果**：
- 场景 4.1：`status="degraded"` 或 `"error"`，`content` 为友好提示，无未捕获异常。
- 场景 4.2：检索降级为「无历史记忆」，`status="ok"` + warning，回答仍正常。
- 场景 4.3：归档 `session_state=ARCHIVE_FAILED`，提示用户，不落盘脏卡片。

---

## 自动化验证（CI，Art. II）

- `pytest tests/unit`：解析、状态机、意图识别、assembler 顺序、schema 校验。
- `pytest tests/integration`：编排工作流（mock LLM/embeddings，无 live API）覆盖场景 1–4。
- `pytest tests/contract`：各接口契约（LLMClient/EmbeddingClient/Memory/KnowledgeCard）。
- 覆盖率门禁：`--cov=src/study_agent --cov-fail-under=80`（Art. II）。
- 类型/风格门禁：`mypy --strict` + `ruff`（Art. I）。

**通过标准**：以上命令全部 exit 0，即视为本特性端到端可用。
