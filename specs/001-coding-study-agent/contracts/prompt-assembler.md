# Contract: PromptAssembler

**Purpose**: 按宪法 Art. I「Prompt 制品化」与 spec FR-014「固定顺序组装」要求，将角色、检索到的长期记忆、当前问题组装成发给 LLM 的消息序列，利用「近因效应」把用户问题置于末尾。

**Type**: 内部接口契约（`Protocol`）。

## 接口签名

```python
class PromptAssembler(Protocol):
    def assemble(
        self,
        user_input: str,
        retrieved: Sequence[RetrievedMemory],
    ) -> list[ChatMessage]:
        """返回 system + 0..n 条上下文 + 末尾 user 消息。"""
```

## 组装顺序契约（FR-014，硬性）

```text
[system] 角色设定 + 核心目标 + 行为准则   ← 来自制品 prompts/role.md
[system] 历史学习档案（检索结果渲染）       ← 来自 retrieved，无关项可标注或省略
[user]   当前最新问题（user_input）         ← 近因焦点，必须置末尾
```

- 反模式禁止：用户问题不得置于历史记忆之前（spec FR-014 / institutions §五）。
- 短期记忆（最近 N 轮）由编排层以 `assistant`/`user` 消息插入到「历史档案」与「当前问题」之间，保持时序。

## 制品化契约（Art. I）

- 模板来源：磁盘文件 `prompts/role.md`（带版本头 `<!-- version: x.y -->`），不是内联字符串。
- `assemble` 在启动时加载模板并缓存；模板变更视为版本化改动（宪法 Art. I）。
- 占位符 `{{long_term_memory_documents}}` / `{{user_input}}` 由 assembler 运行时替换。

## 输出契约

- 返回值非空；最后一条消息 `role == "user"`，`content == user_input`。
- 检索为空时，「历史学习档案」段省略或显式标注「无相关历史」。

## 测试（契约/单元测试，Art. II）

- 顺序断言：最后一条恒为当前 user 问题。
- 占位符替换正确，无残留 `{{ }}`。
- 空检索、单条、多条三种渲染分支。
- 模板加载失败 → 抛 `AssemblerError`，编排层降级。
