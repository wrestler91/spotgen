"""Загрузка шаблонов и оформление данных как блоков, а не инструкций."""
from __future__ import annotations

import json
from string import Template

from . import config
from .guard import SealedPayload


def render(name: str, **parts: str) -> str:
    text = (config.PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
    return Template(text).substitute(**parts).strip()


def data_block(label: str, payload: SealedPayload | None, empty: str = "Нет данных.") -> str:
    if payload is None:
        return f"{label}: {empty}"
    if not isinstance(payload, SealedPayload):
        raise TypeError("В промпт принимается только SealedPayload")
    body = json.dumps(payload.data, ensure_ascii=False, indent=2)
    return f"<данные имя=\"{label}\">\n{body}\n</данные>"


def common_block(rules_core: str) -> str:
    return render("common", rules_core=rules_core)


def norms_block() -> str:
    ruleset = json.loads(config.RULESET_FILE.read_text(encoding="utf-8"))
    comp = ruleset["composition"]
    composition = (
        f"{ruleset['players']} игроков: {comp['civilian']} мирных, шериф, "
        f"{comp['mafia']} мафии, дон"
    )
    fouls = (
        f"3 фола — потеря половины времени речи, {ruleset['foulsRemoved']}-й — удаление"
    )
    notes = " ".join(ruleset.get("notes", []))
    return render("table_norms", composition=composition, fouls=fouls, notes=notes)
