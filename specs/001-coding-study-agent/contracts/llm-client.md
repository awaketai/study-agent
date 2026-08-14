# Contract: LLMClient

**Purpose**: 封装所有「对话生成」与「知识点卡片提炼」的大模型调用，是业务逻辑与具体 LLM 之间的唯一边界（宪法 Art. I 解耦；Art. II 可注入 mock，CI 无 live API）。

**Type**: 内部接口契约（Python `Protocol`）。

## 接口签名

```python
class LLMClient(Protocol):
    def chat(
        self,
        messages: Sequence[ChatMessage],   # 已组装好的完整消息序列
        *,
        stream: bool = False,
        timeout: float | None = None,
    ) -> LLMResult:
        """非流式或聚合流式返回。"""

    def distill_card(
        self,
        conversation: Sequence[ChatMessage],   # 本次会话完整短期对话
        meta: DistillMeta,                      # user_id / start_time / end_time
    ) -> KnowledgeCardDraft:
        """将整场对话提炼为知识点卡片草稿（结构化）。"""
```

## 输入契约

- `ChatMessage`: `{role: "system"|"user"|"assistant", content: str}`。系统消息由 `PromptAssembler` 产出（角色+记忆+准则），LLMClient 不负责组装。
- `DistillMeta`: `{user_id: str, start_time: datetime, end_time: datetime}`，供卡片元数据填充。

## 输出契约

- `LLMResult`: `{content: str, usage: TokenUsage, finish_reason: str}`。
- `KnowledgeCardDraft`: `{title: str, tags: list[str], document: str, mastery_level: MasteryLevel}`（不含 `card_id`/时间戳，由归档层补齐）。结构非法时由 Pydantic 校验抛错 → 归档降级。

## 行为契约（Art. III 优雅降级）

| 场景 | 行为 |
| :--- | :--- |
| 超时 / 网络错误 | 抛 `LLMClientError`；编排层捕获后产出 `AgentResponse(status="degraded")`，不逃逸 |
| 空响应 | 视为 `degraded`，返回兜底文案 |
| 卡片提炼 JSON 不合法 | `distill_card` 抛 `DistillError`；归档记 `ARCHIVE_FAILED` |

## 可替换性

- 默认实现：`OpenAICompatibleClient`（`openai` SDK，base_url/model 由 config 注入）。
- 测试实现：`RecordReplayLLMClient`（读 `tests/fixtures/` 中的录制响应），满足 Art. II「无 live API in CI」。
- 切换供应商：仅替换实现，业务层无感。

## 测试（契约测试，Art. II）

- 对 `KnowledgeCardDraft` 的 schema 做契约测试：合法/非法样本。
- 对 record/replay 实现做回放一致性测试。
