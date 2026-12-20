"""Проверка кандидата проектным `scripts/check.mjs` во временном зеркале проекта."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import config
from .errors import Issue, SpotgenError
from .timeline import legal_targets
from .world import World, spot_core

LINE = re.compile(r"^(?P<file>.+?): \[(?P<code>[A-Z_]+)\] (?P<message>.*)$")
CHECK_TIMEOUT_S = 60


@dataclass(frozen=True)
class ProjectIssues:
    own: tuple[Issue, ...]
    foreign: tuple[Issue, ...]


def _mirror(tmp: Path) -> None:
    root = config.ROOT
    shutil.copytree(root / "scripts", tmp / "scripts")
    shutil.copytree(root / "content", tmp / "content")
    (tmp / "web" / "js").mkdir(parents=True)
    shutil.copytree(root / "web" / "js" / "spot", tmp / "web" / "js" / "spot")
    shutil.copy2(root / "package.json", tmp / "package.json")
    modules = root / "node_modules"
    if not modules.is_dir():
        raise SpotgenError.of(
            "NODE_MODULES_MISSING", "Нет node_modules: зависимости устанавливает оператор (npm install)"
        )
    (tmp / "node_modules").symlink_to(modules)


def _parse(output: str, candidate_rel: str) -> ProjectIssues:
    own, foreign = [], []
    for line in output.splitlines():
        match = LINE.match(line.strip())
        if not match:
            continue
        issue = Issue(match["code"], match["message"], match["file"])
        if match["file"] == candidate_rel:
            own.append(issue)
        else:
            foreign.append(Issue("CONTENT_BROKEN", f"{match['file']}: [{match['code']}] {match['message']}"))
    return ProjectIssues(tuple(own), tuple(foreign))


def project_issues(spot: dict) -> ProjectIssues:
    rel = f"spots/{spot['hero']['role']}/{spot['topic']}/{spot['id']}.json"
    with tempfile.TemporaryDirectory(prefix="spotgen-mirror-") as tmp:
        tmp_path = Path(tmp)
        _mirror(tmp_path)
        target = tmp_path / "content" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(spot, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            proc = subprocess.run(
                ["node", str(tmp_path / "scripts" / "check.mjs")],
                capture_output=True, text=True, shell=False, cwd=tmp_path, timeout=CHECK_TIMEOUT_S,
            )
        except FileNotFoundError:
            raise SpotgenError.of("CHECK_FAILED", "Не найден node")
        except subprocess.TimeoutExpired:
            raise SpotgenError.of("CHECK_FAILED", "check.mjs не завершился вовремя")
    if proc.returncode == 0:
        return ProjectIssues((), ())
    found = _parse(proc.stderr + "\n" + proc.stdout, rel)
    if not found.own and not found.foreign:
        raise SpotgenError.of("CHECK_FAILED", (proc.stderr or proc.stdout).strip()[:500])
    return found


def _placeholder_options(world: World) -> tuple[list[dict], list[dict]]:
    kind = world.question["type"]

    if kind == "free":
        actions = [{"type": "free", "label": "Первый вариант"}, {"type": "free", "label": "Второй вариант"}]
    else:
        actions = [{"type": kind, "target": t} for t in legal_targets(world)[:2]]
    options = [{"key": "AB"[i], "action": a, "text": f"Вариант {i + 1}"} for i, a in enumerate(actions)]
    grades = [{"key": o["key"], "grade": g} for o, g in zip(options, ("best", "err"))]
    return options, grades


def probe_spot(world: World) -> dict:
    """Полный спот с законными пустыми вариантами: проверка ситуации до платных вызовов."""
    options, evaluation = _placeholder_options(world)
    role, topic = world.hero["role"], world.topic
    return {
        "$schema": "../../../schema/spot.schema.json",
        "formatVersion": 1,
        "id": f"{role}-{topic}-999",
        "version": 1,
        "status": "draft",
        "difficulty": 1,
        "layer": "expert",
        "ruleset": "fiim",
        "author": "ai-gen",
        **spot_core(world),
        "options": options,
        "evaluation": evaluation,
        "explanation": {"principle": "Проверочный спот."},
    }


def situation_schema_issues(raw: dict) -> tuple[Issue, ...]:
    """Для структурно неверной ситуации: ajv называет точное поле, jsonschema — нет."""
    sit = raw.get("situation", {})
    fallback = _fallback_spot()
    spot = {**fallback, **{k: sit[k] for k in ("phase", "seats", "hero", "publicLog", "speechTags", "question", "criticalRound") if k in sit}}
    try:
        found = project_issues(spot)
    except SpotgenError:
        return ()
    return tuple(i for i in found.own if i.code == "SCHEMA")


def _fallback_spot() -> dict:
    base = {
        "$schema": "../../../schema/spot.schema.json", "formatVersion": 1,
        "id": "peaceful-nomination-999", "version": 1, "status": "draft",
        "topic": "nomination", "difficulty": 1, "layer": "expert", "ruleset": "fiim", "author": "ai-gen",
        "phase": {"period": "day", "number": 1, "stage": "speeches"},
        "seats": [{"n": n, "status": "alive"} for n in range(1, 11)],
        "hero": {"seat": 2, "role": "peaceful"}, "hiddenKnowledge": {},
        "publicLog": [], "speechTags": [],
        "question": {"type": "nominate", "text": "Кого выставляете?"},
        "options": [
            {"key": "A", "action": {"type": "nominate", "target": 3}, "text": "A"},
            {"key": "B", "action": {"type": "nominate", "target": 4}, "text": "B"},
        ],
        "evaluation": [{"key": "A", "grade": "best"}, {"key": "B", "grade": "err"}],
        "explanation": {"principle": "Проверочный спот."},
    }
    return base
