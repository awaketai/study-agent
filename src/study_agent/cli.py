"""CLI entry point — REPL over the agent (Constitution Art. III: structured output).

Builds the agent from settings + clients, runs an interactive loop, and prints
each :class:`AgentResponse`. Failures are surfaced via response status, never
as crashes.
"""

from __future__ import annotations

import itertools
import sys
import threading
from typing import Literal, TextIO

from rich.console import Console
from rich.markdown import Markdown

from study_agent.assembler import PromptAssembler
from study_agent.config import get_settings
from study_agent.llm.client import OpenAICompatibleClient
from study_agent.llm.embeddings import OpenAICompatibleEmbeddings
from study_agent.memory.long_term import FaissLongTermMemory
from study_agent.orchestrator.graph import StudyAgent
from study_agent.orchestrator.state import ConversationState
from study_agent.schemas import AgentResponse

_SPINNER_FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")


def _is_tty(stream: TextIO) -> bool:
    """Return True if ``stream`` is an interactive terminal (best effort)."""
    try:
        return bool(stream.isatty())
    except Exception:  # noqa: BLE001
        return False


class Spinner:
    """Animated "thinking" indicator shown while the model works.

    Runs a background daemon thread that renders ``<frame> 思考中…`` on a
    carriage-return line. Disabled automatically when the stream is not a TTY
    (so piped/CI/test output stays clean). Use as a context manager:

        with Spinner(stream=out):
            response = agent.handle_turn(state, user_input)
    """

    def __init__(
        self,
        message: str = "思考中",
        *,
        stream: TextIO | None = None,
        interval: float = 0.1,
        enabled: bool | None = None,
    ) -> None:
        self._stream = stream or sys.stderr
        self._enabled = _is_tty(self._stream) if enabled is None else enabled
        self._message = message
        self._interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def __enter__(self) -> Spinner:
        if self._enabled:
            self._thread = threading.Thread(target=self._spin, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, *exc: object) -> Literal[False]:
        if not self._enabled or self._thread is None:
            return False
        self._stop.set()
        self._thread.join(timeout=2.0)
        # Clear the spinner line before the real output lands.
        self._stream.write("\r" + " " * (len(self._message) + 6) + "\r")
        self._stream.flush()
        return False

    @property
    def enabled(self) -> bool:
        """Whether the spinner is actually animating."""
        return self._enabled

    def _spin(self) -> None:
        for frame in itertools.cycle(_SPINNER_FRAMES):
            if self._stop.is_set():
                return
            self._stream.write(f"\r{frame} {self._message}…")
            self._stream.flush()
            self._stop.wait(self._interval)


def build_agent() -> StudyAgent:
    """Construct a production StudyAgent from settings."""
    settings = get_settings()
    llm = OpenAICompatibleClient(settings)
    embeddings = OpenAICompatibleEmbeddings(settings)
    long_term = FaissLongTermMemory(embeddings, data_dir=settings.data_dir)
    assembler = PromptAssembler()
    return StudyAgent(
        llm=llm,
        embeddings=embeddings,
        long_term=long_term,
        assembler=assembler,
        top_k=settings.retrieval_top_k,
    )


def _format(response: AgentResponse) -> str:
    """Human-readable rendering of an AgentResponse."""
    parts = [response.content]
    if response.warnings:
        parts.append("（提示: " + "; ".join(response.warnings) + "）")
    if response.session_state:
        parts.append(f"[{response.session_state.value}]")
    return "\n".join(parts)


def _print_response(console: Console, out: TextIO, response: AgentResponse) -> None:
    """Render the reply as Markdown; meta lines stay plain text.

    ``Console`` drops colors/styles automatically when ``out`` is not a TTY
    (pipes, test streams), so piped output stays clean.
    """
    console.print(Markdown(response.content))
    if response.warnings:
        out.write("（提示: " + "; ".join(response.warnings) + "）\n")
    if response.session_state:
        out.write(f"[{response.session_state.value}]\n")
    out.write("\n")
    out.flush()


def run_repl(
    agent: StudyAgent,
    user_id: str,
    *,
    stream: TextIO | None = None,
    spinner_enabled: bool | None = None,
) -> None:
    """Run the interactive read-eval-print loop."""
    out = stream or sys.stdout
    console = Console(file=out)
    state = ConversationState.fresh(user_id, window=get_settings().short_term_window)
    out.write("编程学习伴读已就绪，输入问题开始学习（输入「结束」归档退出）。\n")
    out.flush()
    for raw in sys.stdin:
        user_input = raw.strip()
        if not user_input:
            continue
        with Spinner("思考中", stream=out, enabled=spinner_enabled):
            response = agent.handle_turn(state, user_input)
        _print_response(console, out, response)
        if response.session_state and response.session_state.value in (
            "ENDED",
            "ARCHIVE_FAILED",
        ):
            break


def main() -> int:
    """Console-script entry point."""
    import argparse

    parser = argparse.ArgumentParser(prog="study-agent")
    parser.add_argument("--user", default="local", help="user id (memory scope)")
    parser.add_argument(
        "--no-spinner",
        action="store_true",
        help="disable the thinking spinner",
    )
    args = parser.parse_args()
    try:
        agent = build_agent()
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write(f"启动失败：{exc}\n")
        return 1
    run_repl(agent, args.user, spinner_enabled=False if args.no_spinner else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
