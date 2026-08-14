"""Tests for the CLI Spinner (thinking indicator)."""

from __future__ import annotations

import io
import time

from study_agent.cli import Spinner


class _FakeTTY(io.StringIO):
    """A StringIO that claims to be a TTY."""

    def isatty(self) -> bool:  # type: ignore[override]
        return True


def test_spinner_disabled_for_non_tty_stream() -> None:
    out = io.StringIO()  # not a tty
    with Spinner(stream=out) as sp:
        time.sleep(0.05)
    assert sp.enabled is False
    assert out.getvalue() == ""  # nothing written


def test_spinner_animates_and_clears_line_when_enabled() -> None:
    out = _FakeTTY()
    with Spinner("思考中", stream=out, interval=0.01) as sp:
        assert sp.enabled is True
        time.sleep(0.05)  # let a few frames render
    text = out.getvalue()
    # At least one frame rendered with the message.
    assert "思考中" in text
    # Line was cleared on exit (carriage return + spaces).
    assert "\r" in text


def test_spinner_respects_forced_enabled_on_non_tty() -> None:
    out = io.StringIO()
    with Spinner(stream=out, enabled=True, interval=0.01):
        time.sleep(0.03)
    assert "思考中" in out.getvalue()
