"""Unit tests for end-session intent detection (T030)."""

from __future__ import annotations

import pytest

from study_agent.orchestrator.intent import detect_end_session


@pytest.mark.parametrize(
    "text",
    [
        "结束",
        "今天就学到这里",
        "今天学到这里，谢谢",
        "退出",
        "拜拜",
        "再见",
        "done",
        "Exit",
        "bye",
        "我先去忙了",
        "下次再聊",
    ],
)
def test_end_phrases_detected(text: str) -> None:
    assert detect_end_session(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "什么是 GMP 调度？",
        "再举个例子",
        "刚才那句什么意思",
        "Go 的 channel 怎么用",
        "",
        "   ",
    ],
)
def test_non_end_phrases_not_detected(text: str) -> None:
    assert detect_end_session(text) is False
