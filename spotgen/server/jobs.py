"""Одна фоновая задача за раз с прогрессом; страница опрашивает её состояние."""
from __future__ import annotations

import secrets
import sys
import threading
import traceback
from dataclasses import asdict, dataclass
from typing import Callable

from ..errors import SpotgenError
from ..llm import CallNotice

Work = Callable[["JobProgress"], dict]


@dataclass(frozen=True)
class JobSnapshot:
    id: str
    kind: str
    status: str  # running | done | error
    stage: str = ""
    done: int = 0
    total: int = 0
    result: dict | None = None
    issues: tuple[dict, ...] = ()

    def to_dict(self) -> dict:
        return {**asdict(self), "issues": list(self.issues)}


class JobProgress:
    """Потокобезопасный счётчик: вызовы claude приходят из пула потоков."""

    def __init__(self):
        self._lock = threading.Lock()
        self._stage = ""
        self._total = 0
        self._done = 0

    def stage(self, key: str) -> None:
        with self._lock:
            self._stage = key

    def plan(self, total: int) -> None:
        with self._lock:
            self._total = total

    def observe(self, notice: CallNotice) -> None:
        if notice.event != "done":
            return
        with self._lock:
            self._done += 1

    def read(self) -> tuple[str, int, int]:
        with self._lock:
            done = min(self._done, self._total) if self._total > 0 else self._done
            return self._stage, done, self._total


class JobManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._progress: JobProgress | None = None
        self._state: dict | None = None  # id, kind, status, result, issues

    def submit(self, kind: str, work: Work) -> JobSnapshot:
        with self._lock:
            if self._state and self._state["status"] == "running":
                raise SpotgenError.of("JOB_BUSY", f"Уже выполняется задача: {self._state['kind']}")
            progress = JobProgress()
            self._progress = progress
            self._state = {"id": secrets.token_hex(8), "kind": kind, "status": "running", "result": None, "issues": ()}
            job_id = self._state["id"]
        threading.Thread(target=self._run, args=(job_id, work, progress), daemon=True).start()
        return self.current()

    def _run(self, job_id: str, work: Work, progress: JobProgress) -> None:
        try:
            result, status, issues = work(progress), "done", ()
        except SpotgenError as err:  # включая UsageLimitError: код сохраняется
            result, status = None, "error"
            issues = tuple({"code": i.code, "message": i.message} for i in err.issues)
        except Exception as err:  # noqa: BLE001 - задача не должна падать молча
            traceback.print_exc(file=sys.stderr)
            result, status = None, "error"
            issues = ({"code": "INTERNAL", "message": f"Внутренняя ошибка: {type(err).__name__}"},)
        with self._lock:
            if self._state and self._state["id"] == job_id:
                self._state.update(status=status, result=result, issues=issues)

    def current(self) -> JobSnapshot | None:
        with self._lock:
            if self._state is None or self._progress is None:
                return None
            stage, done, total = self._progress.read()
            return JobSnapshot(stage=stage, done=done, total=total, **self._state)


