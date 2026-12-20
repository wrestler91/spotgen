"""Типы ошибок и замечаний."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    file: str = ""


def format_issue(issue: Issue) -> str:
    if issue.file:
        return f"{issue.file}: [{issue.code}] {issue.message}"
    return f"[{issue.code}] {issue.message}"


class SpotgenError(Exception):
    def __init__(self, *issues: Issue):
        super().__init__("; ".join(format_issue(i) for i in issues))
        self.issues: tuple[Issue, ...] = tuple(issues)

    @classmethod
    def of(cls, code: str, message: str, file: str = "") -> "SpotgenError":
        return cls(Issue(code, message, file))


class UsageLimitError(SpotgenError):
    """Исчерпан лимит подписки: повтор бесполезен."""
