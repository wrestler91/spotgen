"""Загрузка знаний и песочница для агентов с инструментами."""
from __future__ import annotations

import hashlib
import shutil
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Mapping

from . import config, references as refs
from .errors import SpotgenError

REQUIRED = ("rules-core.md", "rules-full.md", "book/INDEX.md")


@dataclass(frozen=True)
class Knowledge:
    rules_core: str
    compass: Mapping[str, str]
    knowledge_id: str
    references: tuple[refs.Reference, ...] = ()

    def references_for(self, role: str) -> tuple[refs.Reference, ...]:
        return refs.for_role(self.references, role)

    def references_index(self, role: str) -> str:
        own = self.references_for(role)
        return refs.index_text(own) if own else ""

    def id_for(self, role: str) -> str:
        """Ключ кэша ответов: меняется вместе с эталонами этой роли."""
        own = self.references_for(role)
        return f"{self.knowledge_id}:{refs.digest(own)}" if own else self.knowledge_id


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
    found = refs.load_references()
    refs.sync_index(found)
    return Knowledge(rules_core, compass, digest.hexdigest(), found)


@contextmanager
def sandbox(references: tuple[refs.Reference, ...] = (), with_book: bool = True) -> Iterator[Path]:
    """Копия knowledge/ во временном каталоге вне репозитория (без CLAUDE.md выше)."""
    with tempfile.TemporaryDirectory(prefix="spotgen-sandbox-") as tmp:
        target = Path(tmp)
        for name in ("rules-full.md", "book") if with_book else ():
            src = config.KNOWLEDGE_DIR / name
            if src.is_dir():
                shutil.copytree(src, target / name)
            else:
                shutil.copy2(src, target / name)
        for ref in references:
            copy = target / "references" / ref.path
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_text(ref.text, encoding="utf-8")
        yield target


@contextmanager
def empty_dir() -> Iterator[Path]:
    with tempfile.TemporaryDirectory(prefix="spotgen-empty-") as tmp:
        yield Path(tmp)
