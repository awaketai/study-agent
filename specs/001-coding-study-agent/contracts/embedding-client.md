# Contract: EmbeddingClient

**Purpose**: 封装文本向量化调用，供 FAISS 检索与写入复用；是嵌入模型与业务逻辑之间的边界（Art. I 解耦；Art. II 可 mock）。

**Type**: 内部接口契约（Python `Protocol`）。

## 接口签名

```python
class EmbeddingClient(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """返回与输入等长、维度固定的向量列表。"""

    @property
    def dimension(self) -> int:
        """向量维度（用于初始化 FAISS 索引）。"""
```

## 输入/输出契约

- 输入：非空字符串序列。
- 输出：`len(output) == len(input)`；每条向量 `len == self.dimension`；所有向量维度一致。
- 单条与批量等价：`embed([x])[0] == embed_one(x)`（实现内可统一）。

## 缓存（Art. IV）

- 同输入文本的向量化结果 MUST 可缓存（键 = 文本哈希），避免重复计费与延迟。
- 默认进程内 LRU；接口不变，缓存为实现细节。

## 可替换性

- 默认实现：`OpenAICompatibleEmbeddings`（走 LLM 供应商 `/v1/embeddings`，R1）。
- 备选实现：本地 `SentenceTransformersEmbeddings`（Roadmap，离线/隐私）。
- 测试实现：`HashingEmbeddings`（确定性伪向量，零依赖，利于单测/集成测回放）。

## 错误（Art. III）

- 超时/网络错误 → `EmbeddingClientError`；编排层在检索/归档节点捕获，检索失败降级为「无历史记忆」（`status=ok` + warning），归档失败记 `ARCHIVE_FAILED`。

## 测试（契约测试，Art. II）

- 维度一致性、输入输出等长契约。
- 缓存命中不重复调用。
