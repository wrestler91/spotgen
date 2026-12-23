"""Загрузка шаблонов и оформление данных как блоков, а не инструкций."""
from __future__ import annotations

import json
from string import Template

from . import config
from .errors import SpotgenError
from .guard import SealedPayload
from .timeline import LIFT_LABELS


MAX_STANDARDS_CHARS = 12000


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


def references_block(index: str, topic: str | None) -> str:
    """Пустая строка, если эталонов для роли нет: промпт остаётся прежним."""
    return render("references", index=index.strip(), topic=topic or "не указана") + "\n\n" if index else ""


def standards_block() -> str:
    """Негласные стандарты современной игры: все *.md из knowledge/standards/, кроме README."""
    texts = [
        p.read_text(encoding="utf-8").strip()
        for p in sorted(config.STANDARDS_DIR.glob("*.md")) if p.name != "README.md"
    ]
    texts = [t for t in texts if t]
    if not texts:
        return ""
    body = "\n\n".join(texts)
    if len(body) > MAX_STANDARDS_CHARS:
        raise SpotgenError.of(
            "STANDARDS_TOO_LONG",
            f"Стандартов {len(body)} знаков, лимит {MAX_STANDARDS_CHARS}: сократи файлы в {config.STANDARDS_DIR}",
        )
    return (
        "\n\nНегласные стандарты современной игры. Они не записаны в официальных правилах, "
        "но стол играет по ним: учитывай их, чтобы верно понимать контекст ситуации.\n\n" + body
    )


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
    return render("table_norms", composition=composition, fouls=fouls, notes=notes, standards=standards_block())


def moment_block(facts: dict | None, audience: str) -> str:
    """Пустая строка вне переголосования и подъёма: промпт остаётся прежним."""
    if facts is None:
        return ""
    seats = ", ".join(map(str, facts["candidates"]))
    if facts["kind"] == "revote":
        return (
            f"\n- Идёт переголосование: голоса поровну поделили места {seats}. Снова голосуют все живые "
            f"({facts['living']}). Голос, отданный раньше, ни к чему не обязывает."
        )
    lines = [
        f"- Идёт голосование за подъём всех поделивших: места {seats}. За столом живых: {facts['living']}, "
        f"для подъёма нужно голосов: {facts['votesNeeded']}."
    ]
    if audience == "role":
        lines.append('- `lift` — "for" или "against" по каждому месту, обязательно; `vote` не заполняй.')
    else:
        first, second = LIFT_LABELS
        lines.append(f"- Ровно два варианта типа `free` с `label` «{first}» и «{second}».")
    return "\n" + "\n".join(lines)
