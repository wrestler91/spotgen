"""Диалог о недостающих данных и подтверждение нормализованной ситуации."""
from __future__ import annotations

import copy
import re
import sys
from typing import Callable

from .completeness import MissingItem
from .day_votes import seats_text
from .timeline import leaders, log_moment
from .world import World

Ask = Callable[[str], str]
SEAT_MAX = 10
CHECK_ENTRY = re.compile(r"^\s*(\d{1,2})\s*:\s*(\d{1,2}|-)\s*(\w+)?\s*$")
AGREEMENT_ENTRY = re.compile(r"^\s*(\d{1,2})\s*:\s*(\d{1,2}|-)\s*$")
BALLOT_ENTRY = re.compile(r"^\s*(\d{1,2})\s*:\s*([\d\s]+)$")
NOMINATION_ENTRY = re.compile(r"^\s*(\d{1,2})\s*>\s*(\d{1,2})\s*$")
ROLE_WORDS = {
    "mafia": "mafia", "мафия": "mafia", "мафии": "mafia", "чёрный": "mafia", "черный": "mafia",
    "don": "don", "дон": "don", "sheriff": "sheriff", "шериф": "sheriff",
}
QUESTION_TYPES = ("vote", "nominate", "shoot", "check", "free")


class AnswerError(ValueError):
    """Ответ не разобран; текст объясняет почему."""


def _seat_no(token: str) -> int:
    value = int(token)
    if not 1 <= value <= SEAT_MAX:
        raise AnswerError(f"Место {value} вне диапазона 1–{SEAT_MAX}")
    return value


def parse_roles(answer: str) -> list[dict]:
    """«2 6 mafia, 8 don» -> три записи. Несколько мест на одну роль допустимо."""
    entries = []
    for chunk in re.split(r"[,;]", answer):
        words = [ROLE_WORDS[w] for w in re.findall(r"[^\W\d_]+", chunk.casefold()) if w in ROLE_WORDS]
        seats = re.findall(r"\d+", chunk)
        if not chunk.strip():
            continue
        if len(words) != 1 or not seats:
            raise AnswerError(f"«{chunk.strip()}»: нужны места и одна роль (mafia, don, sheriff), например «2 6 mafia»")
        entries += [{"seat": _seat_no(n), "role": words[0]} for n in seats]
    if not entries:
        raise AnswerError("Пустой ответ")
    return entries


def parse_checks(answer: str, results: tuple[str, ...]) -> list[dict]:
    """Одна или несколько записей через запятую: «1:3 red, 2:6 black»."""
    return [_parse_check(part, results) for part in re.split(r"[,;]", answer) if part.strip()]


CHECK_ALIASES = (
    (r"\bnot[\s_-]*sheriff\b|не[\s-]*шериф", "notSheriff"),
    (r"\b(?:красн\w*|red)\b", "red"),
    (r"\b(?:ч[её]рн\w*|black)\b", "black"),
    (r"\b(?:шериф\w*|sheriff)\b", "sheriff"),
)


def _check_words(answer: str) -> str:
    for pattern, word in CHECK_ALIASES:
        answer = re.sub(pattern, word, answer, flags=re.IGNORECASE)
    return answer


def _parse_check(answer: str, results: tuple[str, ...]) -> dict:
    answer = _check_words(answer)
    m = CHECK_ENTRY.match(answer)
    if not m:
        raise AnswerError("Формат «ночь:место результат», например «1:7 %s» или «2:-» (проверки не было)" % results[0])
    night = int(m[1])
    if m[2] == "-":
        return {"night": night, "seat": None, "result": results[0]}
    if m[3] not in results:
        raise AnswerError(f"Результат должен быть одним из: {', '.join(results)}")
    return {"night": night, "seat": _seat_no(m[2]), "result": m[3]}


def parse_split(answer: str) -> dict:
    """«1 10, решил 10»: пара (1-й и второй) и кто решил (1 или 10)."""
    numbers = [int(n) for n in re.findall(r"\d+", answer)]
    if len(numbers) != 3:
        raise AnswerError("Нужно три числа: оба места пары и кто решил (1 — просил 1-й, 10 — выбрал 10-й), например «1 10 10»")
    a, b, decided = numbers
    for n in (a, b):
        _seat_no(str(n))
    if a == b or 1 not in (a, b):
        raise AnswerError("В паре должен быть 1-й игрок и ещё один, другой")
    if decided not in (1, 10):
        raise AnswerError("Решил — 1 (просил 1-й) или 10 (выбрал 10-й)")
    return {"type": "split", "day": 1, "seats": [a, b], "decidedBy": decided}


def parse_agreement(answer: str) -> dict:
    m = AGREEMENT_ENTRY.match(answer)
    if not m:
        raise AnswerError("Формат «ночь:место» или «ночь:-», например «3:5»")
    return {"night": int(m[1]), "seat": None if m[2] == "-" else _seat_no(m[2])}


def parse_ballots(answer: str) -> list[dict]:
    ballots = []
    for part in answer.split(";"):
        m = BALLOT_ENTRY.match(part)
        if not m:
            raise AnswerError("Формат «кого: кто голосовал; …», например «7: 2 3 5; 8: 4 6»")
        ballots.append({"target": _seat_no(m[1]), "voters": [_seat_no(v) for v in m[2].split()]})
    return ballots


def parse_nominations(answer: str) -> list[tuple[int, int]]:
    pairs = []
    for part in re.split(r"[,;]", answer):
        if not part.strip():
            continue
        m = NOMINATION_ENTRY.match(part)
        if not m:
            raise AnswerError("Формат «кто>кого» через запятую, например «8>7, 5>3»")
        pairs.append((_seat_no(m[1]), _seat_no(m[2])))
    if not pairs:
        raise AnswerError("Пустой ответ")
    return pairs


def parse_phase(answer: str) -> dict:
    m = re.match(r"^\s*(day|night|день|ночь)\s+(\d+)\s*(\w+)?\s*$", answer, re.IGNORECASE)
    if not m:
        raise AnswerError("Формат «day 3 vote» или «night 3» (стадии: speeches, nomination, vote)")
    period = "day" if m[1].lower() in ("day", "день") else "night"
    stage = "night" if period == "night" else (m[3] or "").lower()
    if stage not in ("speeches", "nomination", "vote", "night"):
        raise AnswerError("Для дня нужна стадия: speeches, nomination или vote")
    return {"period": period, "number": int(m[2]), "stage": stage}


def parse_question(answer: str) -> dict:
    head, _, hint = answer.partition("|")
    kind, _, text = head.strip().partition(" ")
    if kind not in QUESTION_TYPES or not text.strip():
        raise AnswerError(f"Формат «тип текст | подсказка»; тип: {', '.join(QUESTION_TYPES)}. Пример: «vote В кого голосуете? | За столом 5»")
    question = {"type": kind, "text": text.strip()}
    if hint.strip():
        question["hint"] = hint.strip()
    return question


_interpreter: Callable[[str, str, str], str] | None = None


def set_interpreter(interpreter: Callable[[str, str, str], str] | None) -> None:
    """Включает разбор свободного текста: ответ вне формата переписывает модель."""
    global _interpreter
    _interpreter = interpreter


def _split_prompt(prompt: str) -> tuple[str, str]:
    question, _, example = prompt.partition("\n  пример:")
    return question.strip(), example.strip().rstrip("> ").strip()


def _interpreted(prompt: str, answer: str, parse) -> object | None:
    if _interpreter is None:
        return None
    question, example = _split_prompt(prompt)
    try:
        rewritten = _interpreter(question, example, answer)
        if not rewritten:
            return None
        value = parse(rewritten)
    except (AnswerError, ValueError):
        return None
    print(f"Понял так: {rewritten}", file=sys.stderr)
    return value


def _ask_until(ask: Ask, prompt: str, parse) -> object | None:
    while True:
        answer = ask(prompt)
        if not answer.strip():
            return None
        try:
            return parse(answer)
        except AnswerError as err:
            value = _interpreted(prompt, answer, parse)
            if value is not None:
                return value
            print(f"Не принято: {err} (пустой ответ — прервать)", file=sys.stderr)


def _append(raw: dict, section: str, key: str, entry: dict) -> dict:
    out = copy.deepcopy(raw)
    out.setdefault(section, {}).setdefault(key, []).append(entry)
    return out


def parse_seat(answer: str) -> int:
    if not re.fullmatch(r"\s*\d{1,2}\s*", answer):
        raise AnswerError("Нужен один номер места, например «8»")
    return _seat_no(answer.strip())


def _round_label(log: list[dict], event: dict) -> str:
    """Чем круги одного дня различаются в вопросе."""
    day = event["day"]
    rounds = [e for e in log if e["type"] == "vote" and e["day"] == day]
    index = next(i for i, e in enumerate(rounds) if e is event)
    previous = rounds[index - 1].get("ballots") if index else None
    tied = leaders(previous) if previous else ()
    if len(tied) > 1:
        return f"День {day}, переголосование между {seats_text(tied)}"
    return f"День {day}, круг {index + 1}"


def _fill_partial(event: dict, label: str, ask: Ask) -> bool:
    """Достраивает бюллетень «все кроме»: спрашивает только про исключённых."""
    partial = event.pop("_partial")
    ballots = {partial["target"]: list(partial["voters"])}
    for voter in partial["missing"]:
        target = _ask_until(ask, f"{label}: за кого голосовал {voter}? (номер места): ", parse_seat)
        if target is None:
            event["_partial"] = partial
            return False
        ballots.setdefault(target, []).append(voter)
    event["ballots"] = [{"target": t, "voters": v} for t, v in ballots.items()]
    return True


def fill_ballots(raw: dict, ask: Ask) -> dict | None:
    """Спрашивает голоса для голосований без бюллетеня. None — пользователь прервал."""
    out = copy.deepcopy(raw)
    log = out["situation"]["publicLog"]
    for event in log:
        if event["type"] != "vote" or event.get("ballots") is not None:
            continue
        label = _round_label(log, event)
        if "_partial" in event:
            if not _fill_partial(event, label, ask):
                return None
            continue
        ballots = _ask_until(ask, f"{label}: кто за кого голосовал? (пример: 7: 2 3 5; 8: 4 6): ", parse_ballots)
        if ballots is None:
            return None
        event["ballots"] = ballots
    _fit_to_lift(out["situation"])
    return out


def _fit_to_lift(situation: dict) -> None:
    """После ввода голосов момент может стать подъёмом: вопрос `vote` там не поддержан."""
    from .normalizer import fit_question

    phase, question = situation.get("phase"), situation.get("question")
    if not phase or not question or log_moment(situation["publicLog"], phase)[0] != "lift":
        return
    notes: list[str] = []
    situation["question"] = fit_question(question, phase, situation["hero"]["role"], notes, "lift")
    for note in notes:
        print(note, file=sys.stderr)


def fill_phase(raw: dict, ask: Ask) -> dict | None:
    out = copy.deepcopy(raw)
    phase = _ask_until(ask, "Какая сейчас фаза? (пример: day 3 vote, night 3): ", parse_phase)
    if phase is None:
        return None
    out["situation"]["phase"] = phase
    return out


def _add_nominations(raw: dict, day: int, pairs: list[tuple[int, int]]) -> dict:
    from .normalizer import _event_key

    out = copy.deepcopy(raw)
    log = out["situation"]["publicLog"]
    known = {(e["by"], e["target"]) for e in log if e["type"] == "nomination" and e["day"] == day}
    log += [{"type": "nomination", "day": day, "by": b, "target": t} for b, t in pairs if (b, t) not in known]
    log.sort(key=_event_key)
    return out


def complete(raw: dict, missing: tuple[MissingItem, ...], ask: Ask) -> dict | None:
    """Возвращает новый вход с одним ответом на каждый ответимый пункт. None — прервано
    или остались пункты, которые диалог не умеет закрывать."""
    out = copy.deepcopy(raw)
    for item in missing:
        prompt = f"{item.message}\n  пример: {item.example}\n> "
        if item.path == "world.trueRoles":
            entries = _ask_until(ask, prompt, parse_roles)
            if entries is None:
                return None
            for entry in entries:
                out = _append(out, "world", "trueRoles", entry)
        elif item.path in ("world.sheriffChecks", "world.donChecks"):
            results = ("red", "black") if item.path.endswith("sheriffChecks") else ("sheriff", "notSheriff")
            entries = _ask_until(ask, prompt, lambda a: parse_checks(a, results))
            if entries is None:
                return None
            for entry in entries:
                out = _append(out, "world", item.path.split(".")[1], entry)
        elif item.path == "world.agreement":
            entry = _ask_until(ask, prompt, parse_agreement)
            if entry is None:
                return None
            out = _append(out, "world", "agreement", entry)
        elif item.path == "situation.publicLog":
            entry = _ask_until(ask, prompt, parse_split)
            if entry is None:
                return None
            out["situation"]["publicLog"] = [entry, *out["situation"]["publicLog"]]
        elif item.path.startswith("situation.nominations."):
            pairs = _ask_until(ask, prompt, parse_nominations)
            if pairs is None:
                return None
            out = _add_nominations(out, int(item.path.rsplit(".", 1)[1]), pairs)
        elif item.path == "situation.question":
            question = _ask_until(ask, prompt, parse_question)
            if question is None:
                return None
            out["situation"]["question"] = question
        elif item.path == "topic":
            slug = _ask_until(ask, prompt, lambda a: a.strip() or None)
            if slug is None:
                return None
            out["topic"] = slug
        else:
            return None  # места и прочее проще поправить в сохранённом JSON
    return out


def summary(world: World) -> str:
    lines = [f"Герой: место {world.hero['seat']}, роль {world.hero['role']}; тема: {world.topic}"]
    lines.append(f"Фаза: {world.phase['period']} {world.phase['number']}, стадия {world.phase['stage']}")
    for e in world.public_log:
        lines.append("  " + ", ".join(f"{k}={v}" for k, v in e.items()))
    if world.true_roles:
        lines.append("Роли: " + ", ".join(f"{r['seat']}={r['role']}" for r in world.true_roles))
    for name, checks in (("Проверки шерифа", world.sheriff_checks), ("Проверки дона", world.don_checks)):
        if checks:
            lines.append(f"{name}: " + ", ".join(f"н{c['night']}:{c['seat']}={c['result']}" for c in checks))
    lines += [f"Факт стола: {f}" for f in world.table_facts]
    q = world.question or {}
    lines.append(f"Вопрос ({q.get('type')}): {q.get('text')} | {q.get('hint', '')}")
    return "\n".join(lines)


def confirm(world: World, ask: Ask) -> bool:
    print(summary(world))
    return ask("Всё верно? Продолжить? [y/N] ").strip().lower() in ("y", "д", "yes", "да")
