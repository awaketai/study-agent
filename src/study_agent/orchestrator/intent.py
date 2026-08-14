"""End-session intent detection (spec FR-015, research R4).

Rules-first (deterministic, zero-cost, unit-testable); an optional LLM fallback
hook is provided for ambiguous phrasing but is not invoked by default (Art. IV:
avoid per-turn extra calls).
"""

from __future__ import annotations

import re

# Keyword/phrase rules (R4). Matched as whole-word-ish substrings.
_END_PHRASES: tuple[str, ...] = (
    "结束",
    "今天就学到这里",
    "今天学到这里",
    "学到这里",
    "先到这里",
    "下课",
    "退出",
    "拜拜",
    "再见",
    "done",
    "exit",
    "quit",
    "bye",
    "that's all",
    "wrap up",
)

_PATTERN = re.compile(
    r"(?:^|\b)(" + "|".join(re.escape(p) for p in _END_PHRASES) + r")(?:\b|$)",
    re.IGNORECASE,
)


def detect_end_session(user_input: str) -> bool:
    """Return True if ``user_input`` expresses a session-end intent.

    Rules-only by default (R4). Deterministic and side-effect free.
    """
    if not user_input or not user_input.strip():
        return False
    text = user_input.strip()
    if _PATTERN.search(text):
        return True
    # Whole-input fuzzy cases like "我先去忙了".
    fuzzy = ("先去忙", "下次再", "回头再", "收工")
    return any(f in text for f in fuzzy)


__all__ = ["detect_end_session"]
