# study-agent · 编程学习伴读 Agent

一位资深「编程语言专家」+ 用户专属「私人学习伴读」。基于 Python 构建：讲清编程底层原理（而非止步于能跑的代码）、用已掌握概念类比新概念、查漏补缺，并跨会话记忆每位用户的专属学习档案。

> 治理依据：[`constitution.md`](.specify/memory/constitution.md)（宪法）
> 功能规格：[`spec.md`](specs/001-coding-study-agent/spec.md)
> 系统指令（角色灵魂）：[`institutions.md`](institutions.md)

---

## 目录

- [核心特性](#核心特性)
- [架构与工作流](#架构与工作流)
- [记忆架构](#记忆架构)
- [技术栈](#技术栈)
- [快速开始](#快速开始)
- [作为库使用](#作为库使用)
- [配置项](#配置项)
- [数据存储布局](#数据存储布局)
- [测试与质量门禁](#测试与质量门禁)
- [项目结构](#项目结构)
- [核心模块说明](#核心模块说明)
- [设计决策](#设计决策)
- [常见问题](#常见问题)
- [Roadmap](#roadmap暂不在范围)

---

## 核心特性

| 特性 | 说明 |
| :--- | :--- |
| **深挖原理** | 讲清「为什么」（MVCC、Epoll、GMP 调度…），循序渐进拆解，必要时配伪代码/图示 |
| **双层记忆** | 短期（会话内最近 N 轮上下文）+ 长期（跨会话 RAG 学习档案） |
| **个性化类比** | 用长期记忆中**已掌握**的概念，类比讲解**待加强**的新概念 |
| **查漏补缺** | 识别用户的理解偏差，温和指出错误位置并引导 |
| **防幻觉** | 检索到的「形似实不相关」历史记忆会被甄别忽略，避免答非所问 |
| **优雅降级** | 超时、工具错误、幻觉守卫统一转为结构化响应，绝不裸崩 |
| **Prompt 制品化** | 角色与提炼模板为受版本控制的文件制品，非内联字符串 |

---

## 架构与工作流

**双层记忆 + 自研薄编排层 + 固定顺序 Prompt 组装**（宪法 Art. V：编排层刻意不引入框架）。

### 会话进行中（每轮触发）

```
用户输入
   │
   ├─[US3] 检测「结束」意图？ ──是──▶ 会话结束归档流程
   │                                  │
   │否                                ▼
   ├─[US2] 向量化输入 → FAISS 检索相关长期记忆（RAG）
   ├─[US4] 记忆甄别：丢弃低相关度噪声（防幻觉）
   ├─[US1] 组装 Prompt：角色 → 短期历史 → 检索记忆 → 当前问题（近因聚焦）
   ├─      调用 LLM 生成回答
   └─      追加本轮到短期记忆，返回结构化 AgentResponse
```

### 会话结束归档（检测到「结束/退出」意图触发）

```
完整短期对话 ──▶ LLM 提炼为「知识点卡片」JSON
            ──▶ Pydantic 校验（非法 → ARCHIVE_FAILED 降级）
            ──▶ document 向量化入 FAISS + metadata 写入旁路存储
            ──▶ 清空短期记忆，会话状态 ENDED
```

> Prompt 组装顺序严格遵循「角色 → 历史记忆 → 当前问题」，利用大模型近年效应把用户问题置于末尾，确保回答聚焦（FR-014）。

---

## 记忆架构

### 短期记忆（Short-term Memory）

- 范围：当前这「一堂课」的对话上下文。
- 实现：进程内 `collections.deque(maxlen=N)`，默认 `N=20`，超出自动丢弃最旧轮次。
- 用途：「再举个例子」「刚才那句什么意思」等上下文回顾。
- 生命周期：**会话结束即清空**。

### 长期记忆（Long-term Memory）

- 范围：用户专属「学习档案」，跨会话持久化。
- 实现：**RAG** —— FAISS 存向量，JSON 存元数据（FAISS 原生不存 metadata）。
- 内容：**提炼后的知识点卡片**，非原始对话（省 token、信息密度高）。
- 归档时机：**会话结束时统一归档**（非每轮总结），让 LLM 在全局视角下提炼高质量档案。

### 知识点卡片（Knowledge Card）

```json
{
  "document": "用户提问：……\n核心解答：……（被向量化，用于语义检索）",
  "metadata": {
    "title": "本次会话的总结性标题",
    "tags": ["go", "channel", "并发"],
    "start_time": "2026-08-13T10:00:00Z",
    "end_time": "2026-08-13T11:00:00Z",
    "mastery_level": "已掌握 | 有待加强 | 存在误区"
  }
}
```

- `document`：高密度正文，被向量化，用于语义相似度搜索。
- `tags`：技术标签，用于**硬性过滤**，精准圈定检索范围（FR-006）。
- `start_time`/`end_time`：判断知识点是新进展还是陈旧疑问。
- `mastery_level`：掌握程度，驱动查漏补缺与（未来）复习策略。

---

## 技术栈

| 层 | 选型 | 说明 |
| :--- | :--- | :--- |
| 语言 | **Python 3.11+** | PEP 8 / mypy strict（宪法 Art. I） |
| 大模型 | **兼容 OpenAI 协议的 LLM** | 对话生成 + 卡片提炼；协议兼容便于切换供应商 |
| 检索 | **RAG** | 每轮基于输入检索长期记忆作为回答背景 |
| 向量库 | **FAISS** | `document` 向量化 + metadata 旁路存储 |
| 嵌入 | **复用 LLM 供应商 embeddings 接口** | 经 `EmbeddingClient` 接口封装，可替换为本地模型 |
| 编排 | **自研薄编排层** | loop + 纯函数节点 + State dataclass；MVP 工作流简单（宪法 Art. V） |
| 短期记忆 | **内存** | `deque(maxlen=N)` |
| 结构校验 | **Pydantic v2** | 卡片 / 响应 / 配置 schema 校验 |
| 测试 | **pytest + pytest-mock + pytest-cov** | 无 live API（宪法 Art. II） |

---

## 快速开始

### 1. 安装

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
```

### 2. 配置

```bash
cp .env.example .env   # 填入你的 endpoint / api_key / model
```

### 3. 运行

```bash
study-agent --user alice
# 或
python -m study_agent.cli --user alice
```

进入交互式 REPL：

```
编程学习伴读已就绪，输入问题开始学习（输入「结束」归档退出）。
> Go 的 GMP 调度模型是怎么工作的？
GMP 是 Go 运行时的调度模型……（原理级讲解）
> 能用伪代码说明一下吗？
承接上文……（基于短期记忆的连贯回答）
> 结束
本次学习已归档：Go GMP 调度（有待加强）。再见！ [ENDED]
```

> 输入「结束」「今天就学到这里」「退出」「done」「bye」等触发归档并退出。

---

## 作为库使用

不必走 CLI，可直接在代码中驱动 Agent（便于嵌入其他应用）：

```python
from study_agent.assembler import PromptAssembler
from study_agent.llm.client import OpenAICompatibleClient
from study_agent.llm.embeddings import OpenAICompatibleEmbeddings
from study_agent.memory.long_term import FaissLongTermMemory
from study_agent.orchestrator.graph import StudyAgent
from study_agent.orchestrator.state import ConversationState

agent = StudyAgent(
    llm=OpenAICompatibleClient(),
    embeddings=OpenAICompatibleEmbeddings(),
    long_term=FaissLongTermMemory(OpenAICompatibleEmbeddings(), data_dir="data"),
    assembler=PromptAssembler(),
    top_k=5,
)

state = ConversationState.fresh(user_id="alice")
response = agent.handle_turn(state, "MySQL 的 MVCC 是怎么实现的？")
print(response.content)        # 回答正文
print(response.status)         # ok / degraded / error
print(response.warnings)       # 非致命提示（如「已忽略 N 条无关记忆」）

# 结束并归档
agent.handle_turn(state, "结束")
```

所有交互统一返回 [`AgentResponse`](src/study_agent/schemas.py)：`content` / `status` / `session_state` / `usage` / `warnings`（宪法 Art. III 一致响应契约）。

---

## 配置项

通过环境变量配置（前缀 `STUDY_AGENT_`），详见 [`.env.example`](.env.example) 与 [`config.py`](src/study_agent/config.py)：

| 变量 | 默认 | 说明 |
| :--- | :--- | :--- |
| `STUDY_AGENT_LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI 兼容 endpoint |
| `STUDY_AGENT_LLM_API_KEY` | _(空)_ | API Key |
| `STUDY_AGENT_LLM_MODEL` | `gpt-4o-mini` | 对话/提炼模型 |
| `STUDY_AGENT_EMBEDDING_MODEL` | `text-embedding-3-small` | 嵌入模型 |
| `STUDY_AGENT_EMBEDDING_DIM` | `1536` | 嵌入维度（**须与模型一致**） |
| `STUDY_AGENT_DATA_DIR` | `data` | 长期记忆存储根目录 |
| `STUDY_AGENT_SHORT_TERM_WINDOW` | `20` | 短期记忆保留轮数 N |
| `STUDY_AGENT_RETRIEVAL_TOP_K` | `5` | RAG 每次检索返回卡片数 |
| `STUDY_AGENT_LLM_TIMEOUT_S` | `30` | 单次调用超时（秒，优雅降级） |

---

## 数据存储布局

长期记忆按用户隔离落盘：

```
data/
└── <user_id>/
    ├── index.faiss        # 该用户的向量索引（document 向量化）
    └── metadata.json      # 该用户的知识点卡片元数据（{card_id: {...}}）
```

- FAISS 仅存向量与整数 `card_id`；元数据（title/tags/time/mastery）存于 JSON 旁路文件。
- 多用户严格隔离：用户 A 的检索不会命中用户 B 的卡片。
- `data/` 已在 `.gitignore` 中，不会入库。

---

## 测试与质量门禁

```bash
pytest                              # 全部测试（无 live API）
pytest --cov=study_agent            # 覆盖率，门禁 ≥80%
pytest -m contract                  # 仅契约测试
pytest -m integration               # 仅集成测试
mypy --strict src/study_agent       # 类型检查（宪法 Art. I）
ruff check src/study_agent tests    # 风格检查
```

**当前状态：**

| 门禁 | 结果 |
| :--- | :--- |
| `ruff`（src + tests） | ✅ 全部通过 |
| `mypy --strict` | ✅ 17 个源文件无问题 |
| `pytest` | ✅ 70 通过 |
| 覆盖率 | ✅ **89.4%**（门禁 80%） |

CI 内所有 LLM/嵌入调用走 [`tests/fixtures/doubles.py`](tests/fixtures/doubles.py) 的确定性替身：

- `HashingEmbeddings`：基于文本哈希的稳定伪向量（零依赖、可回放）。
- `RecordReplayLLMClient`：按输入脚本化返回，从不访问网络。

测试分三层：`tests/unit/`（纯逻辑）、`tests/integration/`（编排工作流）、`tests/contract/`（接口契约）。

---

## 项目结构

```text
src/study_agent/
├── __init__.py
├── config.py              # Settings（Pydantic BaseSettings）
├── schemas.py             # Pydantic 数据契约（Message/Card/AgentResponse…）
├── errors.py              # 领域异常层级（优雅降级）
├── assembler.py           # Prompt 组装（角色→记忆→问题）
├── cli.py                 # CLI 入口（REPL）
├── llm/
│   ├── client.py          # LLMClient 协议 + OpenAI 兼容实现 + 流式
│   └── embeddings.py      # EmbeddingClient 协议 + 实现 + 缓存
├── memory/
│   ├── short_term.py      # 短期记忆（deque maxlen=N）
│   └── long_term.py       # 长期记忆（FAISS + JSON 旁路 + 检索缓存）
└── orchestrator/
    ├── state.py           # ConversationState（会话状态机）
    ├── nodes.py           # 纯函数节点（assemble/generate/update…）
    ├── intent.py          # 会话结束意图识别（规则优先）
    └── graph.py           # 自研编排：对话循环 + 归档流程

prompts/                   # versioned prompt 制品（宪法 Art. I）
├── role.md                # 角色 + 核心目标 + 行为准则（对话用）
└── distillation.md        # 知识点卡片提炼模板（归档用）

tests/
├── unit/                  # 解析、状态机、意图、assembler、流式/记账
├── integration/           # 对话循环、个性化、归档、降级、CLI
├── contract/              # LLMClient/Embedding/Memory/Card 契约
└── fixtures/doubles.py    # 确定性测试替身

specs/001-coding-study-agent/   # Spec Kit 设计文档
├── spec.md  plan.md  tasks.md  research.md  data-model.md  quickstart.md
└── contracts/                  # 接口契约文档
```

---

## 核心模块说明

| 模块 | 职责 | 关键约束 |
| :--- | :--- | :--- |
| `llm/client.py` | LLM 对话 + 卡片提炼的唯一边界 | Protocol 接口；可注入 mock（Art. I 解耦） |
| `llm/embeddings.py` | 文本向量化 + 结果缓存 | 同输入命中缓存，省成本（Art. IV） |
| `memory/short_term.py` | 会话内上下文 | `maxlen=N`，会话结束清空 |
| `memory/long_term.py` | 跨会话 RAG 档案 | 用户隔离 + tag 硬过滤 + 检索缓存 |
| `assembler.py` | 固定顺序组装 Prompt | 当前问题恒置末尾（FR-014） |
| `orchestrator/graph.py` | 两个工作流的调度 | 一切异常→`AgentResponse`（Art. III） |
| `orchestrator/intent.py` | 结束意图识别 | 规则优先、零额外调用（Art. IV） |
| `schemas.py` | 全局数据契约 | Pydantic 校验，卡片非法即降级 |

---

## 设计决策

关键选型与理由记录于 [`specs/001-coding-study-agent/research.md`](specs/001-coding-study-agent/research.md)：

- **R1 嵌入模型**：复用 LLM 供应商 embeddings 接口（接口封装，可替换）。
- **R2 FAISS 元数据**：JSON 旁路存储，按 user_id 分文件。
- **R3 短期记忆 N**：默认 20，配置可调。
- **R4 结束意图**：规则优先 + LLM 兜底（默认仅规则，省调用）。
- **R5 编排框架**：自研薄层（Art. V 对照 LangGraph，MVP 不过度引入）。

接口契约详见 [`specs/001-coding-study-agent/contracts/`](specs/001-coding-study-agent/contracts/)。

---

## 常见问题

- **`STUDY_AGENT_EMBEDDING_DIM` 必须与嵌入模型一致**，否则 FAISS 索引维度不匹配会报错。
- **首次使用某用户时长期记忆为空属正常**：Agent 会正常作答，待会话结束归档后才有档案。
- **离线/无网络测试**：直接 `pytest`，全部走确定性替身，无需任何 API Key。
- **想换 LLM 供应商**：只要兼容 OpenAI 协议，改 `LLM_BASE_URL`/`LLM_API_KEY`/`LLM_MODEL` 即可，业务层无感。
- **想用本地嵌入模型**：实现 `EmbeddingClient` 协议替换默认实现即可。

---

## Roadmap（暂不在范围）

- **工具调用**：执行代码、抓取报错、检索官方文档。
- **主动复习**：基于 `mastery_level` 与 `end_time`，在用户再次进入时推送薄弱知识点。
- **多模态讲解**：按用户偏好（图文 / 代码 / 图示）调整讲解形式。
- **编排层迁移**：工作流复杂化后评估迁移 LangGraph。
