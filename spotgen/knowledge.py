"""Загрузка знаний и песочница для агентов с инструментами."""
from __future__ import annotations

import hashlib
import shutil
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Mapping

from . import config
from .errors import SpotgenError

REQUIRED = ("rules-core.md", "rules-full.md", "book/INDEX.md")


@dataclass(frozen=True)
class Knowledge:
    rules_core: str
    compass: Mapping[str, str]
    knowledge_id: str


def _missing(path: Path) -> SpotgenError:
    return SpotgenError.of(
        "KNOWLEDGE_MISSING",
        f"Нет или пусто: {path}. Выполни: python3 -m spotgen prepare",
    )


def load_knowledge() -> Knowledge:
    digest = hashlib.sha256()
    for name in REQUIRED:
        path = config.KNOWLEDGE_DIR / name
        if not path.is_file() or path.stat().st_size == 0:
            raise _missing(path)
        digest.update(path.read_bytes())
    compass = {}
    for role in config.ROLES:
        path = config.COMPASS_DIR / f"{role}.md"
        if not path.is_file() or path.stat().st_size == 0:
            raise _missing(path)
        compass[role] = path.read_text(encoding="utf-8")
    rules_core = (config.KNOWLEDGE_DIR / "rules-core.md").read_text(encoding="utf-8")
    return Knowledge(rules_core, compass, digest.hexdigest())


@contextmanager
def sandbox() -> Iterator[Path]:
    """Копия knowledge/ во временном каталоге вне репозитория (без CLAUDE.md выше)."""
    with tempfile.TemporaryDirectory(prefix="spotgen-sandbox-") as tmp:
        target = Path(tmp)
        for name in ("rules-full.md", "book"):
            src = config.KNOWLEDGE_DIR / name
            if src.is_dir():
                shutil.copytree(src, target / name)
            else:
                shutil.copy2(src, target / name)
        yield target


@contextmanager
def empty_dir() -> Iterator[Path]:
    with tempfile.TemporaryDirectory(prefix="spotgen-empty-") as tmp:
        yield Path(tmp)
