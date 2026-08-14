# Contract: Memory Stores

**Purpose**: 定义双层记忆的存储与检索接口。短期内存态、长期 FAISS+JSON 持久态（R2）。两者均封装为接口，便于 mock 与多用户隔离（Art. I 解耦；Art. II 可测）。

---

## ShortTermMemory

**Type**: 内部接口契约（`Protocol`）。

```python
class ShortTermMemory(Protocol):
    def append(self, message: Message) -> None: ...        # 追加一轮；超 N 自动丢弃最旧
    def history(self) -> list[Message]: ...                 # 返回最近 N 轮（顺序）
    def clear(self) -> None: ...                            # 会话结束清空（FR-002）
```

**契约**：
- 容量上限 N（默认 20，R3，可配置）；`append` 后 `len <= N`。
- `history()` 返回顺序与追加一致；`clear()` 后为空。
- 默认实现：`DequeShortTermMemory(deque(maxlen=N))`。
- 生命周期绑定单个 `ConversationSession`，进程内存，不落盘。

**测试**：容量截断、顺序、清空。

---

## LongTermMemory（RAG）

**Type**: 内部接口契约（`Protocol`）。

```python
class LongTermMemory(Protocol):
    def add(self, card: KnowledgeCard) -> int:
        """写入卡片：document 向量化入 FAISS + metadata 入旁路存储；返回 card_id。"""

    def retrieve(
        self,
        query: str,
        user_id: str,
        *,
        top_k: int = 5,
        tag_filter: list[str] | None = None,
    ) -> list[RetrievedMemory]:
        """按语义相似度检索该用户的卡片，可选 tags 硬性过滤（FR-004/FR-006）。"""
```

**契约**：
- **隔离**：`retrieve` 仅返回 `user_id` 匹配的卡片（多用户隔离）。
- **存储分工**（R2）：FAISS 存向量与 `card_id`；`data/<user_id>/metadata.json` 存元数据；`data/<user_id>/index.faiss` 存索引。
- **过滤**：`tag_filter` 非空时，先按 tags 过滤元数据集合，再在其上做向量近邻（硬性过滤，精准圈定范围，spec FR-006）。
- **空库**：库为空或无命中 → 返回 `[]`，不报错（spec 边界：全新用户正常作答）。
- **检索结果缓存**（Art. IV）：键 `(embed(query), user_id, top_k, tag_filter)`，进程内可缓存。

**默认实现**：`FaissLongTermMemory`（依赖 `EmbeddingClient` + `faiss`）。

**错误（Art. III）**：
- 索引文件损坏/IO 失败 → `MemoryStoreError`；检索时降级为空结果 + warning，归档时记 `ARCHIVE_FAILED`。

**测试**：
- 契约测试：写入后可被语义命中；`tag_filter` 过滤正确；用户隔离（A 写入 B 检索不到）；空库返回空。
- 用 `HashingEmbeddings` 保证确定性。
