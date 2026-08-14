"""Application configuration for the study-agent.

Constitution Art. I: typed, strict settings. All runtime knobs live here so
behavior is configurable without code changes (Art. IV budgets: N, top_k).
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment / ``.env``.

    Attributes:
        llm_base_url: OpenAI-compatible chat API base URL.
        llm_api_key: API key for the chat (LLM) provider.
        llm_model: Chat model name.
        embedding_base_url: Base URL for the embeddings API. May differ from
            the chat provider — not every chat provider offers embeddings
            (e.g. DeepSeek has none). Defaults to ``llm_base_url``.
        embedding_api_key: API key for embeddings. Defaults to ``llm_api_key``.
        embedding_model: Embedding model name.
        embedding_dim: Vector dimension (must match the embedding model).
        data_dir: Root directory for per-user FAISS indexes + metadata.
        short_term_window: N — recent turns kept in short-term memory (R3).
        retrieval_top_k: Cards returned per RAG retrieval.
        llm_timeout_s: Per-call timeout for graceful degradation (Art. III).
        llm_disable_thinking: Send ``thinking={"type": "disabled"}`` for hybrid
            reasoning models (e.g. DeepSeek) whose hidden chain-of-thought can
            exceed the per-call timeout by an order of magnitude.
    """

    model_config = SettingsConfigDict(
        env_prefix="STUDY_AGENT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_base_url: str = Field(default="https://api.openai.com/v1")
    llm_api_key: str = Field(default="")
    llm_model: str = Field(default="gpt-4o-mini")
    embedding_base_url: str = Field(default="")
    embedding_api_key: str = Field(default="")
    embedding_model: str = Field(default="text-embedding-3-small")
    embedding_dim: int = Field(default=1536)
    data_dir: str = Field(default="data")
    short_term_window: int = Field(default=20, ge=1)
    retrieval_top_k: int = Field(default=5, ge=1)
    llm_timeout_s: float = Field(default=30.0, gt=0)
    llm_disable_thinking: bool = Field(default=False)

    @property
    def effective_embedding_base_url(self) -> str:
        """Embeddings base URL, falling back to the chat base URL."""
        return self.embedding_base_url or self.llm_base_url

    @property
    def effective_embedding_api_key(self) -> str:
        """Embeddings API key, falling back to the chat key."""
        return self.embedding_api_key or self.llm_api_key


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a process-wide cached :class:`Settings` instance."""
    return Settings()
