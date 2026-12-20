"""Каталог запуска и сохранённые ответы."""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from . import config
from .errors import SpotgenError

_SAFE = re.compile(r"[^\w.-]+", re.UNICODE)


def _safe(name: str) -> str:
    return _SAFE.sub("_", name)


class RunLog:
    def __init__(self, path: Path):
        self.path = path
        self._calls = path / "calls"
        self._calls.mkdir(parents=True, exist_ok=True)

    @classmethod
    def create(cls, name: str) -> "RunLog":
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        for n in range(1, 100):  # два запуска в одну секунду получают разные каталоги
            suffix = "" if n == 1 else f"-{n}"
            path = config.RUNS_DIR / f"{stamp}-{_safe(name)}{suffix}"
            try:
                path.mkdir(parents=True)
            except FileExistsError:
                continue
            return cls(path)
        raise SpotgenError.of("RUN_NOT_CREATED", f"Не удалось создать каталог запуска в {config.RUNS_DIR}")

    @classmethod
    def open(cls, path: str | Path) -> "RunLog":
        p = Path(path)
        if not p.is_dir():
            raise SpotgenError.of("RUN_NOT_FOUND", f"Каталог запуска не найден: {p}")
        return cls(p)

    def remove(self) -> None:
        """Удаляет каталог запуска. Только прямые потомки runs/: чужой путь не трогаем."""
        target = self.path.resolve()
        if target.parent != config.RUNS_DIR.resolve() or not target.is_dir():
            raise SpotgenError.of("RUN_NOT_REMOVED", f"Не каталог запуска в {config.RUNS_DIR}: {self.path}")
        shutil.rmtree(target)

    @staticmethod
    def all_runs() -> list[Path]:
        """Каталоги запусков; служебные файлы (.selftest.json) не входят."""
        if not config.RUNS_DIR.is_dir():
            return []
        return sorted(p for p in config.RUNS_DIR.iterdir() if p.is_dir() and not p.is_symlink())

    def write(self, name: str, data: Any) -> Path:
        target = self.path / name
        target.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return target

    def read(self, name: str) -> Any | None:
        target = self.path / name
        if not target.is_file():
            return None
        return json.loads(target.read_text(encoding="utf-8"))

    def stored(self, label: str, key: str) -> dict | None:
        target = self._calls / f"{_safe(label)}.json"
        if not target.is_file():
            return None
        record = json.loads(target.read_text(encoding="utf-8"))
        return record["result"] if record.get("key") == key else None

    def store(self, label: str, key: str, data: dict) -> None:
        target = self._calls / f"{_safe(label)}.json"
        target.write_text(
            json.dumps({"key": key, "result": data}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def discard_from(self, labels: tuple[str, ...]) -> None:
        for label in labels:
            (self._calls / f"{_safe(label)}.json").unlink(missing_ok=True)
