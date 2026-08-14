# Contract: AgentResponse（统一交互契约）

**Purpose**: 宪法 Art. III 要求所有 Agent 交互（CLI/API）返回一致的响应结构，并优雅降级。本契约定义该结构化信封。实体字段见 [data-model.md E6](../data-model.md)。

**Type**: 对外交互契约（CLI / 未来 API 共用）。

## 形态

```json
{
  "content": "回答正文或降级/错误提示",
  "status": "ok | degraded | error",
  "session_state": "ACTIVE | ARCHIVING | ENDED | ARCHIVE_FAILED",
  "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total": 0},
  "warnings": ["检索无命中", "已忽略 2 条无关历史记忆"]
}
```

## 字段契约

| 字段 | 必填 | 规则 |
| :--- | :--- | :--- |
| `content` | 是 | 任何情况下非空；失败时为面向用户的可读提示 |
| `status` | 是 | 三值之一；语义见下 |
| `session_state` | 否 | 仅在状态变化（如归档完成）时携带 |
| `usage` | 否 | 成功应答时记账（Art. IV）；失败可缺省 |
| `warnings` | 否 | 非致命提示列表；可为空 |

## status 语义与降级矩阵（Art. III）

| status | 触发条件 | content 内容 | 用户感知 |
| :--- | :--- | :--- | :--- |
| `ok` | 正常生成 | 完整原理讲解 | 正常 |
| `degraded` | 检索失败/部分超时/记忆甄别忽略/卡片校验异常但可继续 | 正常或带说明的回答 + warnings | 正常，附带提示 |
| `error` | LLM 完全不可用且无兜底 | 友好错误文案（如「暂时无法回答，请重试」） | 明确失败，不崩溃 |

**硬性规则**：任何异常不得以未捕获形式逃逸到调用方；编排层 MUST 将其转为对应 `status`。

## 流式行为（Art. III / Art. IV）

- 流式模式下，先返回 `status` 头与 token 流，末尾汇总 `usage`。
- 首 token 目标 < 800ms（Art. IV）；超时降级为非流式兜底。

## 一致性（Art. III 学习助手专项）

- 跨主题、跨会话 tone/深度/反馈结构一致：由 `prompts/role.md` 制品保证，不依赖运行时随机。
- 错误/降级文案统一措辞，避免不同路径风格漂移。

## 测试（契约测试，Art. II）

- 每类 `status` 都有构造路径的契约测试。
- 异常→`degraded`/`error` 的转译覆盖（注入抛错的 mock client）。
- `content` 在所有状态下非空。
