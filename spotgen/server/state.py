"""Общее состояние веб-сессии: текущий запуск, ответ агентов и диалог отзыва."""
from __future__ import annotations

import secrets
import threading

from ..feedback_flow import FeedbackSession
from ..runlog import RunLog
from .jobs import JobManager


class WebState:
    def __init__(self):
        self.token = secrets.token_urlsafe(32)
        self.jobs = JobManager()
        self._lock = threading.Lock()
        self.run: RunLog | None = None
        self.analysis: dict | None = None
        self.feedback: FeedbackSession | None = None
        self.ask: dict | None = None
        self.outcome: dict | None = None

    def set_analysis(self, run: RunLog, summary: dict) -> None:
        with self._lock:
            self.run, self.analysis = run, summary
            self.feedback = self.ask = self.outcome = None

    def set_feedback(self, session: FeedbackSession | None, ask: dict | None, outcome: dict | None) -> None:
        with self._lock:
            self.feedback, self.ask, self.outcome = session, ask, outcome

    def clear_run(self) -> None:
        with self._lock:
            self.run = self.analysis = self.feedback = self.ask = None

    def snapshot(self) -> dict:
        job = self.jobs.current()
        with self._lock:
            return {
                "job": job.to_dict() if job else None,
                "analysis": self.analysis,
                "feedback": {"ask": self.ask, "outcome": self.outcome},
                "runDir": str(self.run.path) if self.run else None,
            }
