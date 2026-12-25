"""Проверка текстов, видимых до ответа, на раскрытие ролей и скрытых фактов."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import Issue
from .world import World, hero_hidden_knowledge

ROLE_WORD = r"(?:дон\w*|шериф\w*|мафи\w+|чёрн\w+|черн\w+|красн\w+)"
SEAT = r"(\d{1,2})"
STRONG = (
    re.compile(rf"(?<!\d){SEAT}\s*(?:—|–|-|:|это)\s*(?:{ROLE_WORD})", re.IGNORECASE),
    re.compile(rf"\b(?:шериф|дон)\w*\s*(?:—|–|-|:|это)?\s*(?:№|номер|место|игрок\w*)?\s*{SEAT}(?!\d)", re.IGNORECASE),
)
WEAK = re.compile(rf"(?<!\d){SEAT}(?!\d)")
ROLE_ONLY = re.compile(r"(?:дон\w*|шериф\w*|мафи\w+)", re.IGNORECASE)
OPINION = ("для всего стола", "считает", "версия", "версии", "условие спота", "принимает", "по мнению")
PUBLIC_SUBJECT_TAGS = (
    "check_red", "check_black", "accuses", "defends", "red_sure", "red_lean", "suspects", "not_red", "black_between",
    "fits_version", "trusts_sheriff", "distrusts_sheriff", "sheriff_opened",
)
INTERNAL_WORDS = ("trueroles", "winplan", "проекци", "агент", "судья-эксперт", "эталон")
GRADE_WORDS = ("лучший ход", "ошибк", "неточност", "правильный ход")


@dataclass(frozen=True)
class LeakReport:
    errors: tuple[Issue, ...]
    warnings: tuple[Issue, ...]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"[.!?;\n]", text) if s.strip()]


def _public_seats(world: World) -> set[int]:
    """Места, о роли или цвете которых уже есть публичные данные, или известные герою."""
    known = {t["speaker"] for t in world.speech_tags if t["tag"] == "claim_sheriff"}
    for t in world.speech_tags:
        if t["tag"] in PUBLIC_SUBJECT_TAGS:
            known.update(t.get("args", []))
    hk = hero_hidden_knowledge(world)
    known.update(p["seat"] for p in hk.get("partners", []))
    known.update(c["seat"] for c in hk.get("checks", []))
    known.add(world.hero["seat"])
    return known


def _strong_seats(sentence: str) -> set[int]:
    return {int(m.group(1)) for rx in STRONG for m in rx.finditer(sentence)}


def _texts(world: World) -> list[tuple[str, str]]:
    q = world.question or {}
    out = [("question.text", q.get("text", "")), ("question.hint", q.get("hint", ""))]
    out += [(f"tableFacts[{i}]", t) for i, t in enumerate(world.table_facts)]
    return [(name, text) for name, text in out if text]


def input_leaks(world: World) -> LeakReport:
    errors: list[Issue] = []
    warnings: list[Issue] = []
    public = _public_seats(world)
    for name, text in _texts(world):
        for sentence in _sentences(text):
            opinion = any(m in sentence.lower() for m in OPINION)
            strong = _strong_seats(sentence)
            for seat in sorted(strong - public):
                issue = Issue("LEAK_ROLE", f"{name}: «{sentence}» называет роль или цвет места {seat}, которого нет в публичных данных")
                (warnings if opinion else errors).append(issue)
            if not strong and not opinion and ROLE_ONLY.search(sentence) and WEAK.search(sentence):
                warnings.append(Issue("LEAK_ROLE_WEAK", f"{name}: «{sentence}» упоминает место и роль"))
    errors += _agreement_issue(world)
    return LeakReport(tuple(errors), tuple(warnings))


def _agreement_issue(world: World) -> list[Issue]:
    q = world.question or {}
    if world.hero["role"] not in ("mafia", "don") or q.get("type") != "shoot":
        return []
    night = world.phase["number"]
    agreed = next((a["seat"] for a in world.agreement or () if a["night"] == night and a["seat"] is not None), None)
    if agreed is None or re.search(rf"(?<!\d){agreed}(?!\d)", q.get("hint", "")):
        return []
    return [Issue("AGREEMENT_NOT_IN_HINT", f"Договорённый отстрел места {agreed} не упомянут в hint: оценка зависела бы от скрытого факта")]


def option_leaks(options: list[dict]) -> tuple[Issue, ...]:
    issues = []
    for opt in options:
        texts = [opt.get("text", "")]
        if opt["action"].get("type") == "free":
            texts.append(opt["action"].get("label", ""))
        for text in texts:
            low = text.lower()
            if any(w in low for w in INTERNAL_WORDS):
                issues.append(Issue("LEAK_INTERNAL", f"Вариант {opt.get('key', opt.get('id'))}: служебные слова в «{text}»"))
            if any(w in low for w in GRADE_WORDS):
                issues.append(Issue("LEAK_GRADE", f"Вариант {opt.get('key', opt.get('id'))}: слова об оценке в «{text}»"))
    return tuple(issues)
