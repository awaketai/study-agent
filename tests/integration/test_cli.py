"""Smoke tests for the CLI (T042 partial): _format + run_repl over stdin."""

from __future__ import annotations

import io

from study_agent.cli import _format
from study_agent.orchestrator.graph import StudyAgent
from study_agent.schemas import (
    AgentResponse,
    ResponseStatus,
    SessionState,
    TokenUsage,
)
from tests.fixtures.doubles import HashingEmbeddings, RecordReplayLLMClient


def _agent() -> StudyAgent:
    from study_agent.assembler import PromptAssembler

    return StudyAgent(
        llm=RecordReplayLLMClient(chat=lambda m: "讲解完成"),
        embeddings=HashingEmbeddings(),
        long_term=None,
        assembler=PromptAssembler(),
    )


def test_format_includes_warnings_and_state() -> None:
    resp = AgentResponse(
        content="回答",
        status=ResponseStatus.DEGRADED,
        session_state=SessionState.ACTIVE,
        usage=TokenUsage(prompt_tokens=1, completion_tokens=2),
        warnings=["已忽略 1 条无关历史记忆"],
    )
    out = _format(resp)
    assert "回答" in out
    assert "已忽略" in out
    assert "ACTIVE" in out


def test_repl_runs_a_turn_and_stops_on_end(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    agent = _agent()
    fake_stdin = io.StringIO("讲讲 channel\n结束\n")
    out = io.StringIO()
    monkeypatch.setattr("sys.stdin", fake_stdin)
    _run(agent, "u1", out)
    text = out.getvalue()
    assert "讲解完成" in text
    assert "ENDED" in text or "ARCHIVE_FAILED" in text


def test_repl_renders_markdown_not_raw_symbols(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    md = (
        "## sds 扩容流程\n\n"
        "预分配规则如下：\n\n"
        "```c\nsds sdsMakeRoomFor(sds s, size_t addlen);\n```\n"
    )
    agent = StudyAgent(
        llm=RecordReplayLLMClient(chat=lambda m: md),
        embeddings=HashingEmbeddings(),
        long_term=None,
        assembler=_assembler(),
    )
    fake_stdin = io.StringIO("讲讲 sds\n结束\n")
    out = io.StringIO()
    monkeypatch.setattr("sys.stdin", fake_stdin)
    _run(agent, "u1", out)
    text = out.getvalue()
    assert "##" not in text  # heading marker must not leak raw
    assert "```" not in text  # code fence must not leak raw
    assert "sds 扩容流程" in text
    assert "sdsMakeRoomFor" in text  # code content preserved
    assert "ARCHIVE_FAILED" in text  # meta line stays plain, one per line


def _assembler():  # type: ignore[no-untyped-def]
    from study_agent.assembler import PromptAssembler

    return PromptAssembler()


def _run(agent: StudyAgent, user_id: str, out: io.StringIO) -> None:
    from study_agent.cli import run_repl

    run_repl(agent, user_id, stream=out)
