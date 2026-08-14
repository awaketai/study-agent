# Contract: KnowledgeCard Schema（暴露给 LLM 提炼的结构契约）

**Purpose**: spec FR-005~FR-008 要求会话结束提炼出结构化卡片。本契约规定 LLM `distill_card` 必须产出的 JSON schema，作为 LLM 与系统之间的硬性契约（Art. II 契约测试）。实体定义见 [data-model.md E3/E4](../data-model.md)。

**Type**: 数据契约（LLM 输出 → Pydantic 校验）。

## LLM 须产出的 JSON

```json
{
  "title": "Go Channel 底层原理",
  "tags": ["go", "channel", "并发"],
  "document": "用户提问：……\n核心解答：……",
  "mastery_level": "有待加强"
}
```

| 字段 | 规则 |
| :--- | :--- |
| `title` | 非空字符串；本次会话的总结性主题 |
| `tags` | `list[str]`，长度 ≥ 1；技术标签，用于硬性过滤 |
| `document` | 非空；高密度正文（提问 + 答案提炼），将被向量化 |
| `mastery_level` | 必须命中 `已掌握 / 有待加强 / 存在误区` 之一（FR-007） |

## 系统补齐字段（非 LLM 产出）

归档层在落盘前补齐：`card_id`（自增）、`user_id`、`start_time`、`end_time`（取自会话）。

## 校验与降级（Art. III）

- Pydantic 校验失败（缺字段、`mastery_level` 非法、空值）→ 视为提炼失败 → 会话状态转 `ARCHIVE_FAILED`，向用户降级提示，**不落盘脏数据**。
- 校验通过的卡片 → `LongTermMemory.add()`，`document` 经 `EmbeddingClient` 向量化入 FAISS，元数据入旁路存储。

## 提炼 Prompt 制品（Art. I）

- 提炼指令模板置于 `prompts/distillation.md`（带版本头），内含上述 schema 说明与 few-shot 示例，确保输出稳定可解析。
- 模板变更视为版本化改动。

## 测试（契约测试，Art. II）

- 合法 JSON 样本 → 解析为 `KnowledgeCardDraft` 成功。
- 非法样本（缺字段 / 非法枚举 / 空 document）→ 校验抛错，归档降级。
- few-shot 一致性：用录制 LLM 响应回放，断言 schema 稳定。
