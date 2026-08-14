# Data Model: 编程学习伴读 Agent

**Date**: 2026-08-14
**Source**: [spec.md](./spec.md) Key Entities + Functional Requirements

本文档定义核心实体、字段、校验规则与关系。所有实体用 Pydantic v2 模型实现（满足宪法 Art. I 类型严格与 Art. II 契约校验）。实现细节（具体库 API）属 `tasks.md`，此处只描述数据契约。

---

## 实体总览

```text
User 1 ──< ConversationSession 1 ──< Message (短期记忆, N 轮)
User 1 ──< KnowledgeCard (长期记忆, 多张)      KnowledgeCard 1 ──1 RetrievedMemory(检索视图)
```

---

## E1. Message（对话消息）

**用途**：短期记忆的最小单元，构成最近 N 轮对话历史。

| 字段 | 类型 | 必填 | 校验 / 说明 |
| :--- | :--- | :--- | :--- |
| `role` | Enum `{"user","assistant"}` | 是 | 仅这两种角色（系统提示由 assembler 注入，不计入历史） |
| `content` | `str` | 是 | 非空，`len(content) >= 1` |
| `timestamp` | `datetime` (UTC) | 是 | ISO 8601；消息产生时间 |

**关系**：归属于一个 `ConversationSession`；通过 `ShortTermMemory` 以 `deque(maxlen=N)` 维护（N=20，见 [research.md R3](./research.md)）。

---

## E2. ConversationSession（会话）

**用途**：一次连续学习交互，承载短期记忆，是知识点卡片归档的基本单位。

| 字段 | 类型 | 必填 | 校验 / 说明 |
| :--- | :--- | :--- | :--- |
| `session_id` | `str` | 是 | 唯一标识（如 UUID） |
| `user_id` | `str` | 是 | 记忆归属主体；多用户隔离依据（spec Key Entities） |
| `start_time` | `datetime` (UTC) | 是 | 会话开始时间戳，写入卡片 `start_time` |
| `end_time` | `datetime` (UTC) | 否 | 结束时填充，写入卡片 `end_time` |
| `messages` | `deque[Message]` | 是 | `maxlen=N`；会话结束清空（spec FR-002） |

**状态机（State Transitions）**：

```text
[ACTIVE] --结束意图(r4)--> [ARCHIVING] --提炼+写入成功--> [ENDED]
   ^                                              |
   |                                              +-- 失败 --> [ARCHIVE_FAILED](降级提示, 不阻断结束)
新建会话即 ACTIVE
```

- `ACTIVE`：可接收输入、维护短期记忆、产出回答。
- `ARCHIVING`：触发归档（FR-005），LLM 提炼卡片。
- `ENDED`：短期记忆已清空，卡片已落盘（FR-002、FR-008）。
- `ARCHIVE_FAILED`：归档失败时优雅降级（宪法 Art. III），向用户提示但允许结束。

---

## E3. KnowledgeCard（知识点卡片）

**用途**：会话结束的提炼产物，写入长期记忆，支撑语义检索与复习（spec FR-005~FR-008）。

| 字段 | 归属 | 类型 | 必填 | 校验 / 说明 |
| :--- | :--- | :--- | :--- | :--- |
| `document` | 核心文本（被向量化） | `str` | 是 | 「提问 + 答案提炼」高密度正文；非空 |
| `title` | metadata | `str` | 是 | 会话总结性标题；非空 |
| `tags` | metadata | `list[str]` | 是 | 技术标签（如 `go`/`channel`）；≥1 个；用于硬性过滤（FR-006） |
| `start_time` | metadata | `datetime` (UTC) | 是 | 取自会话 `start_time` |
| `end_time` | metadata | `datetime` (UTC) | 是 | 取自会话 `end_time`；`end_time >= start_time` |
| `mastery_level` | metadata | Enum `MasteryLevel` | 是 | 见 E4 |
| `card_id` | 内部 | `int` | 是 | 与 FAISS 向量行号一一对应的全局自增 id（见 R2） |
| `user_id` | metadata | `str` | 是 | 归属用户，多用户隔离 |

**序列化**：
- 向量部分：`embed(document)` → FAISS 一行（`card_id` 为 key）。
- 元数据部分：`{card_id: KnowledgeCardMetadata}` → `data/<user_id>/metadata.json`（R2）。

**JSON 形态（落盘/与 LLM 提炼契约）**：

```json
{
  "document": "用户提问：……\n核心解答：……",
  "metadata": {
    "title": "Go Channel 底层原理",
    "tags": ["go","channel","并发"],
    "start_time": "2026-08-13T10:00:00Z",
    "end_time": "2026-08-13T11:00:00Z",
    "mastery_level": "有待加强",
    "user_id": "u_123"
  }
}
```

---

## E4. MasteryLevel（掌握程度枚举）

**用途**：FR-007 有限集合，驱动查漏补缺与复习。

| 取值 | 含义 |
| :--- | :--- |
| `MASTERED`（已掌握） | 用户已牢固理解；可作为个性化类比的「已知概念」来源（FR-010） |
| `NEEDS_WORK`（有待加强） | 理解不稳固；复习与巩固候选 |
| `MISCONCEPTION`（存在误区） | 明确认知偏差；查漏补缺重点（FR-011） |

校验：LLM 提炼输出必须严格映射到这三值之一；非法值 → 卡片校验失败 → 触发降级（Art. III），不落盘脏数据。

---

## E5. RetrievedMemory（检索视图）

**用途**：RAG 检索返回的历史记忆片段，注入 Prompt 的「历史学习档案」段（FR-004）。是 `KnowledgeCard` 的只读投影，附加相似度分。

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `card_id` | `int` | 来源卡片 id |
| `document` | `str` | 卡片正文（供模型参考） |
| `mastery_level` | `MasteryLevel` | 用于个性化类比与甄别（FR-010、FR-013） |
| `tags` | `list[str]` | 上下文 |
| `score` | `float` | 相似度分（FAISS 返回，`[0,1]` 归一化） |

**关系**：由 `LongTermMemory.retrieve(query, user_id, top_k, tag_filter)` 返回，多条构成 `list[RetrievedMemory]`。

---

## E6. AgentResponse（统一响应契约，Art. III）

**用途**：所有 Agent 交互（CLI/API）返回的统一结构化信封，含成功/降级/错误三类（宪法 Art. III 一致响应与优雅降级）。详见 [contracts/agent-response.md](./contracts/agent-response.md)。

| 字段 | 类型 | 必填 | 说明 |
| :--- | :--- | :--- | :--- |
| `content` | `str` | 是 | 回答正文（成功）或降级/错误提示（失败） |
| `status` | Enum `{"ok","degraded","error"}` | 是 | `ok`=正常；`degraded`=部分失败但已降级应答；`error`=无法应答 |
| `session_state` | Enum（见 E2） | 否 | 当前会话状态（便于前端判断是否已归档） |
| `usage` | `TokenUsage \| None` | 否 | 本轮 token 记账（Art. IV） |
| `warnings` | `list[str]` | 否 | 非致命提示（如「检索无命中」「记忆甄别忽略 N 条」） |

`TokenUsage`：`{prompt_tokens:int, completion_tokens:int, total:int}`。

---

## 校验规则汇总（来自 spec FR）

- **FR-001 / R3**：`Message` 列表上限 N=20，超限自动丢弃最旧。
- **FR-002**：会话 `ENDED` 时 `messages` 清空。
- **FR-006 / FR-007**：`KnowledgeCard` 四要素齐全；`mastery_level` ∈ 三值枚举。
- **FR-013**：检索结果经甄别后无关项被 `warnings` 标注但不影响 `status=ok`。
- **Art. III**：任何异常不得逃逸到调用方，统一转为 `AgentResponse(status=degraded|error)`。
