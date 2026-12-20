"""Эталоны автора: файлы knowledge/references/<роль>/<тема>/NNN.md и индекс index.md."""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping

from . import config
from .errors import Issue, SpotgenError
from .views import hero_view
from .world import World

INDEX_NAME = "index.md"
MAX_NUMBER = 999
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
META_KEYS = ("role", "topic", "question", "alive", "title", "principle", "situationHash")
ROLE_TITLES = {"peaceful": "Мирный", "sheriff": "Шериф", "mafia": "Мафия", "don": "Дон"}
INDEX_HEAD = """# Индекс эталонов

Эталон — решение, подтверждённое или исправленное автором. Найди строку с похожей ситуацией и открой файл.
Файл собирается программой из шапок эталонов: правки здесь будут перезаписаны, правь сами эталоны.
"""


@dataclass(frozen=True)
class Reference:
    path: str  # относительно каталога эталонов: peaceful/two-sheriffs/001.md
    meta: Mapping[str, object]
    text: str


def situation_hash(world: World) -> str:
    """Отпечаток того, что видит герой. Текст вопроса не входит: его формулирует модель."""
    view = hero_view(world)
    view["question"] = (world.question or {}).get("type")
    raw = json.dumps(view, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _parse(path: Path) -> Reference:
    rel = path.relative_to(config.REFERENCES_DIR).as_posix()
    text = path.read_text(encoding="utf-8")
    head = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    try:
        if head is None:
            raise ValueError("нет шапки между строками ---")
        meta = {}
        for line in head[1].splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = json.loads(value)
        absent = [k for k in META_KEYS if k not in meta]
        if absent:
            raise ValueError("нет полей " + ", ".join(absent))
        if rel.split("/")[:2] != [meta["role"], meta["topic"]]:
            raise ValueError("role и topic не совпадают с папкой")
    except ValueError as err:
        raise SpotgenError.of("REFERENCE_FORMAT", f"Эталон не разобран: {err}", str(path))
    return Reference(rel, meta, text)


def load_references() -> tuple[Reference, ...]:
    return tuple(_parse(p) for p in sorted(config.REFERENCES_DIR.glob("*/*/*.md")))


def for_role(references: Iterable[Reference], role: str) -> tuple[Reference, ...]:
    return tuple(r for r in references if r.meta["role"] == role)


def reading_schema(schema: dict, references: Iterable[Reference]) -> dict:
    """Добавляет к схеме ответа отчёт о прочитанных эталонах. Он стоит первым: сначала чтение, потом решение."""
    if not tuple(references):
        return schema
    report = {
        "type": "array",
        "items": {
            "type": "object",
            "required": ["file", "situationHash", "similarity", "reasoning", "bestSolution"],
            "properties": {k: {"type": "string", "minLength": 1}
                           for k in ("file", "situationHash", "similarity", "reasoning", "bestSolution")},
        },
    }
    return {**schema, "required": ["references", *schema["required"]],
            "properties": {"references": report, **schema["properties"]}}


def reading_issues(data: dict, references: Iterable[Reference], topic: str | None) -> tuple[Issue, ...]:
    """Доказательство чтения — situationHash: он есть в шапке файла, но не в индексе."""
    known = {r.path: r for r in references}
    if not known:
        return ()
    issues = []
    for item in data["references"]:
        path = item["file"].removeprefix("references/")
        if path not in known:
            issues.append(Issue("REFERENCE_UNREAD", f"Эталона {item['file']} нет в индексе"))
        elif item["situationHash"] != known[path].meta["situationHash"]:
            issues.append(Issue(
                "REFERENCE_UNREAD",
                f"situationHash эталона {path} не совпадает с файлом: открой references/{path} инструментом Read",
            ))
    same_topic = [path for path, r in known.items() if r.meta["topic"] == topic]
    if not data["references"] and same_topic:
        issues.append(Issue(
            "REFERENCE_UNREAD",
            f"Ты не прочитал ни одного эталона, а по теме {topic} они есть. "
            "Выбери ближайшие по индексу, прочитай их и реши заново",
        ))
    return tuple(issues)


def digest(references: Iterable[Reference]) -> str:
    raw = json.dumps([[r.path, r.text] for r in references], ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cell(value: object) -> str:
    return " ".join(str(value).split()).replace("|", "\\|")


def index_text(references: Iterable[Reference]) -> str:
    refs = tuple(references)
    parts = [INDEX_HEAD]
    for role in config.ROLES:
        own = for_role(refs, role)
        if not own:
            continue
        rows = "\n".join(
            f"| {r.path} | {_cell(r.meta['topic'])} | {_cell(r.meta['question'])} | {_cell(r.meta['alive'])} "
            f"| {_cell(r.meta['title'])} | {_cell(r.meta['principle'])} |"
            for r in own
        )
        parts.append(
            f"## {ROLE_TITLES[role]} ({role})\n\n"
            "| Файл | Тема | Вопрос | Живых | Ситуация | Принцип |\n|---|---|---|---|---|---|\n" + rows + "\n"
        )
    return "\n".join(parts)


def _replace_file(target: Path, text: str) -> None:
    temp = target.with_name(f".{target.name}.tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, target)


def sync_index(references: Iterable[Reference]) -> Path:
    """Приводит index.md в соответствие с файлами (эталон могли поправить или удалить руками)."""
    target = config.REFERENCES_DIR / INDEX_NAME
    text = index_text(references)
    if not target.is_file() or target.read_text(encoding="utf-8") != text:
        target.parent.mkdir(parents=True, exist_ok=True)
        _replace_file(target, text)
    return target


def find_same(world: World) -> Reference | None:
    wanted = (world.hero["role"], world.topic, situation_hash(world))
    for ref in load_references():
        if (ref.meta["role"], ref.meta["topic"], ref.meta["situationHash"]) == wanted:
            return ref
    return None


def _new_path(role: str, topic: str) -> str:
    numbers = [int(p.stem) for p in (config.REFERENCES_DIR / role / topic).glob("*.md") if p.stem.isdigit()]
    number = max(numbers, default=0) + 1
    if number > MAX_NUMBER:
        raise SpotgenError.of("ID_EXHAUSTED", f"В {role}/{topic} уже {MAX_NUMBER} эталонов")
    return f"{role}/{topic}/{number:03d}.md"


def planned_path(meta: Mapping[str, object], replace: Reference | None = None) -> Path:
    """Куда будет записан эталон; файл не создаётся."""
    return config.REFERENCES_DIR / (replace.path if replace else _new_path(str(meta["role"]), str(meta["topic"])))


def save_reference(meta: Mapping[str, object], body: str, replace: Reference | None = None) -> Path:
    """Пишет эталон (новый или вместо `replace`) и обновляет индекс."""
    role, topic = str(meta["role"]), str(meta["topic"])
    if role not in config.ROLES or not SLUG.match(topic):
        raise SpotgenError.of("REFERENCE_FORMAT", f"Недопустимые роль или тема: {role}/{topic}")
    head = "\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in meta.items())
    target = planned_path(meta, replace)
    target.parent.mkdir(parents=True, exist_ok=True)
    _replace_file(target, f"---\n{head}\n---\n\n{body.strip()}\n")
    sync_index(load_references())
    return target
