"""Сборка файла спота из анализа и атомарная запись."""
from __future__ import annotations

import json
import os
import random
import re
from pathlib import Path

from . import config
from .errors import SpotgenError
from .world import World, spot_core

KEYS = "ABCDE"
MAX_ID = 999


def next_id(role: str, topic: str) -> str:
    pattern = re.compile(rf"^{re.escape(role)}-{re.escape(topic)}-(\d{{3}})\.json$")
    folder = config.SPOTS_DIR / role / topic
    numbers = [int(m[1]) for f in folder.glob("*.json") if (m := pattern.match(f.name))] if folder.is_dir() else []
    number = max(numbers, default=0) + 1
    if number > MAX_ID:
        raise SpotgenError.of("ID_EXHAUSTED", f"В теме {role}/{topic} уже 999 спотов")
    return f"{role}-{topic}-{number:03d}"


def order_options(options: list[dict], spot_id: str) -> tuple[list[dict], dict[str, str]]:
    """Детерминированная перестановка по spot_id, затем ключи A, B, C, D."""
    shuffled = list(options)
    random.Random(spot_id).shuffle(shuffled)
    mapping = {o["id"]: KEYS[i] for i, o in enumerate(shuffled)}
    keyed = [{"key": mapping[o["id"]], "action": o["action"], "text": o["text"]} for o in shuffled]
    return keyed, mapping


def build_spot(world: World, options: list[dict], verdict, spot_id: str) -> dict:
    keyed, mapping = order_options(options, spot_id)
    grades = {k: (g, c) for k, g, c in verdict.grades}
    evaluation = [
        {"key": o["key"], **dict(zip(("grade", "comment"), next(v for k, v in grades.items() if mapping[k] == o["key"])))}
        for o in keyed
    ]
    core = spot_core(world)
    explanation = {k: v for k, v in verdict.explanation.items() if v}
    head = {
        "$schema": "../../../schema/spot.schema.json",
        "formatVersion": 1,
        "id": spot_id,
        "version": 1,
        "status": "draft",
        "topic": core.pop("topic"),
        "difficulty": verdict.difficulty,
        "layer": "expert",
        "ruleset": "fiim",
        "author": "ai-gen",
    }
    true_roles = core.pop("trueRoles", None)
    spot = {**head, **core, "options": keyed, "evaluation": evaluation, "explanation": explanation}
    if true_roles:
        spot["trueRoles"] = true_roles
    return spot


def write_spot(spot: dict, run_dir: Path) -> Path:
    """Файл целиком пишется в каталог запуска и публикуется жёсткой ссылкой:
    она атомарна и не перезаписывает существующий файл."""
    source = run_dir / "spot.json"
    source.write_text(json.dumps(spot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    target = config.SPOTS_DIR / spot["hero"]["role"] / spot["topic"] / f"{spot['id']}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, target)
    except FileExistsError:
        raise SpotgenError.of("FILE_EXISTS", f"Файл уже есть: {target}. Результат: {source}")
    except OSError as err:
        raise SpotgenError.of("WRITE_FAILED", f"Не удалось записать {target}: {err}")
    return target
