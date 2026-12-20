"""Внутренняя модель ситуации (шире файла спота) и разбор строгого входа."""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft7Validator

from . import config
from .errors import Issue, SpotgenError

SITUATION_KEYS = ("phase", "seats", "hero", "publicLog", "speechTags", "criticalRound", "question")
SPOT_KEY_ORDER = (
    "topic", "criticalRound", "phase", "seats", "hero", "hiddenKnowledge",
    "publicLog", "speechTags", "question", "trueRoles",
)
SEAT_OR_NULL = {"anyOf": [{"$ref": "#/$defs/seatNo"}, {"type": "null"}]}


@dataclass(frozen=True)
class World:
    topic: str | None
    phase: dict
    seats: tuple
    hero: dict
    public_log: tuple
    speech_tags: tuple
    critical_round: bool | None
    question: dict | None
    true_roles: tuple
    sheriff_checks: tuple | None
    don_checks: tuple | None
    agreement: tuple | None
    table_facts: tuple
    raw: dict


def _spot_schema() -> dict:
    return json.loads(config.SCHEMA_FILE.read_text(encoding="utf-8"))


def build_input_schema() -> dict:
    """Схема строгого входа: части берутся из схемы спота, чтобы форматы не расходились."""
    props = _spot_schema()["properties"]
    situation = {
        "type": "object",
        "additionalProperties": False,
        "required": ["phase", "seats", "hero", "publicLog"],
        "properties": {k: props[k] for k in SITUATION_KEYS},
    }
    check = lambda results: {  # noqa: E731
        "type": "object", "additionalProperties": False,
        "required": ["night", "seat", "result"],
        "properties": {
            "night": {"type": "integer", "minimum": 1}, "seat": SEAT_OR_NULL,
            "result": {"enum": results},
        },
    }
    world = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "trueRoles": props["trueRoles"],
            "sheriffChecks": {"type": "array", "items": check(["red", "black"])},
            "donChecks": {"type": "array", "items": check(["sheriff", "notSheriff"])},
            "agreement": {
                "type": "array",
                "items": {
                    "type": "object", "additionalProperties": False, "required": ["night", "seat"],
                    "properties": {"night": {"type": "integer", "minimum": 1}, "seat": SEAT_OR_NULL},
                },
            },
            "tableFacts": {"type": "array", "items": {"type": "string", "minLength": 1}},
        },
    }
    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "type": "object",
        "additionalProperties": False,
        "required": ["situation"],
        "properties": {"topic": {"type": "string", "minLength": 1}, "situation": situation, "world": world},
        "$defs": _spot_schema()["$defs"],
    }


def read_json_object(path: str) -> dict:
    """Читает строгий вход: размер ограничен, ошибки JSON — отдельный код."""
    file = Path(path)
    if not file.is_file():
        raise SpotgenError.of("INPUT_NOT_FOUND", f"Файл не найден: {path}")
    if file.stat().st_size > config.MAX_INPUT_BYTES:
        raise SpotgenError.of("INPUT_TOO_LARGE", f"Файл больше {config.MAX_INPUT_BYTES} байт: {path}")
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise SpotgenError.of("INPUT_JSON", f"Некорректный JSON: {err}", path)
    if not isinstance(data, dict):
        raise SpotgenError.of("INPUT_JSON", "Ожидался JSON-объект", path)
    return data


def _tup(value: Any) -> tuple | None:
    return None if value is None else tuple(copy.deepcopy(value))


def parse_world(raw: dict, role: str | None = None) -> World:
    errors = sorted(Draft7Validator(build_input_schema()).iter_errors(raw), key=lambda e: list(e.path))
    if errors:
        from .validate import situation_schema_issues

        found = [
            Issue("INPUT_SCHEMA", f"/{'/'.join(map(str, e.path))}: {e.message}"[:300]) for e in errors
        ]
        if any(list(e.path)[:1] == ["situation"] for e in errors):
            found += list(situation_schema_issues(raw))
        raise SpotgenError(*found)
    sit, world = raw["situation"], raw.get("world", {})
    hero_role = sit["hero"]["role"]
    if role is not None and role != hero_role:
        raise SpotgenError.of("ROLE_CONFLICT", f"--role {role} не совпадает с hero.role {hero_role}")
    return World(
        topic=raw.get("topic"),
        phase=copy.deepcopy(sit["phase"]),
        seats=_tup(sit["seats"]),
        hero=copy.deepcopy(sit["hero"]),
        public_log=_tup(sit["publicLog"]),
        speech_tags=_tup(sit.get("speechTags", [])),
        critical_round=sit.get("criticalRound"),
        question=copy.deepcopy(sit.get("question")),
        true_roles=_tup(world.get("trueRoles", [])),
        sheriff_checks=_tup(world.get("sheriffChecks")),
        don_checks=_tup(world.get("donChecks")),
        agreement=_tup(world.get("agreement")),
        table_facts=_tup(world.get("tableFacts", [])),
        raw=copy.deepcopy(raw),
    )


def role_at(world: World, seat: int) -> str:
    for entry in world.true_roles:
        if entry["seat"] == seat:
            return entry["role"]
    return "peaceful"


def seats_of(world: World, role: str) -> tuple[int, ...]:
    if role == "peaceful":
        return tuple(s["n"] for s in world.seats if role_at(world, s["n"]) == "peaceful")
    return tuple(sorted(e["seat"] for e in world.true_roles if e["role"] == role))


def _real_checks(checks: tuple | None) -> list[dict]:
    return [
        {"night": c["night"], "seat": c["seat"], "result": c["result"]}
        for c in (checks or ()) if c["seat"] is not None
    ]


def hero_hidden_knowledge(world: World) -> dict:
    role, seat = world.hero["role"], world.hero["seat"]
    if role == "peaceful":
        return {}
    if role == "sheriff":
        return {"checks": _real_checks(world.sheriff_checks)}
    others = [
        {"seat": e["seat"], "role": e["role"]}
        for e in world.true_roles if e["role"] in ("mafia", "don") and e["seat"] != seat
    ]
    partners = sorted(others, key=lambda p: (p["role"] != "mafia", p["seat"]))
    if role == "mafia":
        return {"partners": partners}
    return {"partners": partners, "checks": _real_checks(world.don_checks)}


def spot_core(world: World) -> dict:
    """Поля спота, выводимые из ситуации, в порядке существующих спотов."""
    core = {
        "topic": world.topic,
        "criticalRound": world.critical_round,
        "phase": world.phase,
        "seats": list(world.seats),
        "hero": world.hero,
        "hiddenKnowledge": hero_hidden_knowledge(world),
        "publicLog": list(world.public_log),
        "speechTags": list(world.speech_tags),
        "question": world.question,
        "trueRoles": list(world.true_roles),
    }
    return {k: copy.deepcopy(core[k]) for k in SPOT_KEY_ORDER if core[k] is not None}
