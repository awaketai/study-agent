"""Domain error hierarchy (Constitution Art. III graceful degradation).

Every recoverable failure has a typed exception so the orchestrator can map it
to an :class:`AgentResponse` status instead of crashing.
"""

from __future__ import annotations


class StudyAgentError(Exception):
    """Base class for all study-agent domain errors."""


class LLMClientError(StudyAgentError):
    """Chat or distillation call failed (timeout, network, bad response)."""


class EmbeddingClientError(StudyAgentError):
    """Embedding call failed."""


class MemoryStoreError(StudyAgentError):
    """Long-term memory read/write failed (index corruption, IO)."""


class DistillError(StudyAgentError):
    """LLM produced a knowledge-card draft that failed schema validation."""


class AssemblerError(StudyAgentError):
    """Prompt template could not be loaded or assembled."""
