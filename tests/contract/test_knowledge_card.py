"""Contract tests for KnowledgeCard schema & distillation parsing (T029)."""

from __future__ import annotations

import pytest

from study_agent.errors import DistillError
from study_agent.llm.client import _parse_draft
from study_agent.schemas import KnowledgeCardDraft, MasteryLevel


def test_valid_draft_parses() -> None:
    raw = (
        '{"title":"Go Channel","tags":["go","并发"],'
        '"document":"用户提问：…","mastery_level":"已掌握"}'
    )
    draft = _parse_draft(raw)
    assert isinstance(draft, KnowledgeCardDraft)
    assert draft.mastery_level is MasteryLevel.MASTERED


def test_english_mastery_label_accepted() -> None:
    raw = '{"title":"x","tags":["a"],"document":"d","mastery_level":"needs work"}'
    assert _parse_draft(raw).mastery_level is MasteryLevel.NEEDS_WORK


def test_fenced_json_block_parses() -> None:
    raw = '```json\n{"title":"x","tags":["a"],"document":"d","mastery_level":"存在误区"}\n```'
    assert _parse_draft(raw).mastery_level is MasteryLevel.MISCONCEPTION


def test_invalid_json_raises_distill_error() -> None:
    with pytest.raises(DistillError):
        _parse_draft("not json at all")


def test_unknown_mastery_raises_distill_error() -> None:
    raw = '{"title":"x","tags":["a"],"document":"d","mastery_level":"神级"}'
    with pytest.raises(DistillError):
        _parse_draft(raw)


def test_missing_field_raises_distill_error() -> None:
    raw = '{"title":"x","document":"d","mastery_level":"已掌握"}'  # no tags
    with pytest.raises(DistillError):
        _parse_draft(raw)


def test_empty_tags_rejected_by_schema() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        KnowledgeCardDraft(
            title="x", tags=["  "], document="d", mastery_level=MasteryLevel.MASTERED
        )
