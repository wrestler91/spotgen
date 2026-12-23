"""Единственный модуль, который запускает `claude`."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

from jsonschema import Draft7Validator

from . import config
from .errors import Issue, SpotgenError, UsageLimitError
from .runlog import RunLog

TOOLS_ON = "Read,Grep,Glob"
KEEP_CLAUDE_CODE_VARS = frozenset({"CLAUDE_CODE_OAUTH_TOKEN"})

# Подстроки сообщений CLI, по которым различаются классы сбоев.
USAGE_LIMIT_MARKERS = ("usage limit", "limit reached", "out of extra usage")
TRANSIENT_MARKERS = ("429", "overloaded", "rate limit", "rate_limit", "529")

Check = Callable[[dict], Sequence[Issue]]


@dataclass(frozen=True)
class CallNotice:
    event: str  # "start" | "done" | "failed"
    label: str
    cached: bool = False


# Вызывается из рабочих потоков: реализация обязана быть потокобезопасной.
Observer = Callable[[CallNotice], None]


@dataclass(frozen=True)
class LlmRequest:
    label: str
    model: str
    system: str
    user: str
    schema: dict
    cwd: Path
    with_tools: bool = False
    knowledge_id: str = ""


@dataclass(frozen=True)
class LlmResult:
    data: dict
    model_usage: dict = field(default_factory=dict)
    duration_ms: int = 0
    attempts: int = 1


def build_command(request: LlmRequest, output_format: str = "json") -> list[str]:
    cmd = [
        "claude", "-p",
        "--model", request.model,
        "--output-format", output_format,
        "--json-schema", json.dumps(request.schema, ensure_ascii=False, separators=(",", ":")),
        "--system-prompt", request.system,
        "--no-session-persistence",
        *config.ISOLATION_FLAGS,
        "--permission-mode", "dontAsk",
        "--tools", TOOLS_ON if request.with_tools else "",
    ]
    if output_format == "stream-json":
        cmd += ["--verbose", "--include-hook-events"]
    if config.CALL_BUDGET_USD is not None:
        cmd += ["--max-budget-usd", str(config.CALL_BUDGET_USD)]
    return cmd


def build_env() -> dict[str, str]:
    env = {}
    for key, value in os.environ.items():
        if key == "CLAUDECODE" or key.startswith("ANTHROPIC_"):
            continue
        if key.startswith("CLAUDE_CODE_") and key not in KEEP_CLAUDE_CODE_VARS:
            continue
        env[key] = value
    return env


def request_key(request: LlmRequest) -> str:
    raw = json.dumps(
        [request.model, request.system, request.user, request.schema, request.knowledge_id],
        ensure_ascii=False, sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _classify(text: str) -> str:
    low = text.lower()
    if any(m in low for m in USAGE_LIMIT_MARKERS):
        return "usage"
    if any(m in low for m in TRANSIENT_MARKERS):
        return "transient"
    return "other"


def _schema_issues(schema: dict, data: dict) -> tuple[Issue, ...]:
    errors = sorted(Draft7Validator(schema).iter_errors(data), key=lambda e: list(e.path))
    return tuple(
        Issue("LLM_BAD_OUTPUT", f"/{'/'.join(map(str, e.path))}: {e.message}") for e in errors
    )


class LlmClient:
    def __init__(self, max_calls: int, run_log: RunLog | None = None, observer: Observer | None = None):
        self.max_calls = max_calls
        self.run_log = run_log
        self._observer = observer
        self._sem = threading.BoundedSemaphore(config.MAX_PARALLEL)
        self._lock = threading.Lock()
        self._calls = 0
        self.stats: list[dict] = []

    @staticmethod
    def call_budget(agent_calls: int) -> int:
        return agent_calls * config.MAX_ATTEMPTS

    def call(self, request: LlmRequest, check: Check | None = None) -> LlmResult:
        key = request_key(request)
        if self.run_log is not None:
            stored = self.run_log.stored(request.label, key)
            if stored is not None:
                self._notify(CallNotice("done", request.label, cached=True))
                return LlmResult(data=stored, attempts=0)

        self._notify(CallNotice("start", request.label))
        try:
            return self._attempts(request, key, check)
        except SpotgenError:
            self._notify(CallNotice("failed", request.label))
            raise

    def _attempts(self, request: LlmRequest, key: str, check: Check | None) -> LlmResult:
        feedback: tuple[Issue, ...] = ()
        started = time.monotonic()
        for attempt in range(1, config.MAX_ATTEMPTS + 1):
            user = request.user
            if feedback:
                lines = "\n".join(f"- {i.message}" for i in feedback)
                user += f"\n\nПредыдущий ответ отклонён. Исправь:\n{lines}"
            envelope = self._run(request, user)
            data = envelope["structured_output"]
            feedback = _schema_issues(request.schema, data)
            if not feedback and check is not None:
                feedback = tuple(check(data))
            if not feedback:
                if self.run_log is not None:
                    self.run_log.store(request.label, key, data)
                duration = int((time.monotonic() - started) * 1000)
                self._record(request, envelope, attempt, duration)
                self._notify(CallNotice("done", request.label))
                return LlmResult(data, envelope.get("modelUsage", {}), duration, attempt)
        raise SpotgenError(*feedback)

    def _notify(self, notice: CallNotice) -> None:
        if self._observer is not None:
            self._observer(notice)

    def _reserve_call(self) -> None:
        with self._lock:
            if self._calls >= self.max_calls:
                raise SpotgenError.of(
                    "LLM_CALL_LIMIT", f"Превышен лимит вызовов claude: {self.max_calls}"
                )
            self._calls += 1

    def stream(self, request: LlmRequest, user: str) -> list[dict]:
        """Сырой поток событий stream-json; нужен только самопроверке."""
        self._reserve_call()
        with self._sem:
            proc = self._spawn(request, user, "stream-json")
        events = []
        for line in proc.stdout.splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        if not events:
            raise SpotgenError.of("LLM_FAILED", (proc.stderr or "пустой поток").strip()[:500])
        return events

    def _record(self, request: LlmRequest, envelope: dict, attempts: int, duration: int) -> None:
        with self._lock:
            self.stats.append({
                "label": request.label, "model": request.model, "attempts": attempts,
                "duration_ms": duration, "usage": envelope.get("usage", {}),
            })

    def _run(self, request: LlmRequest, user: str) -> dict:
        self._reserve_call()
        transient_seen = False
        while True:
            with self._sem:
                proc = self._spawn(request, user)
            envelope, failure = self._parse(proc)
            if envelope is not None:
                return envelope
            kind = _classify(failure)
            if kind == "usage":
                raise UsageLimitError(Issue("LLM_USAGE_LIMIT", failure))
            if kind == "transient":
                if transient_seen:
                    raise SpotgenError.of("LLM_RATE_LIMIT", failure)
                transient_seen = True
                time.sleep(config.RATE_LIMIT_PAUSE_S)  # семафор уже отпущен
                continue
            raise SpotgenError.of("LLM_FAILED", failure)

    def _spawn(
        self, request: LlmRequest, user: str, output_format: str = "json"
    ) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(
                build_command(request, output_format), input=user, text=True, capture_output=True,
                shell=False, cwd=request.cwd, env=build_env(), timeout=config.CALL_TIMEOUT_S,
            )
        except FileNotFoundError:
            raise SpotgenError.of("CLAUDE_NOT_FOUND", "Команда `claude` не найдена в PATH")
        except subprocess.TimeoutExpired:
            raise SpotgenError.of(
                "LLM_TIMEOUT", f"Вызов {request.label} дольше {config.CALL_TIMEOUT_S} с"
            )

    @staticmethod
    def _parse(proc: subprocess.CompletedProcess) -> tuple[dict | None, str]:
        try:
            envelope = json.loads(proc.stdout)
        except json.JSONDecodeError:
            return None, (proc.stderr or proc.stdout or "пустой ответ").strip()[:500]
        if envelope.get("is_error"):
            detail = envelope.get("result") or proc.stderr or envelope.get("subtype")
            return None, str(detail)[:500]
        if not isinstance(envelope.get("structured_output"), dict):
            raise SpotgenError.of("LLM_BAD_OUTPUT", "В ответе нет structured_output")
        return envelope, ""
