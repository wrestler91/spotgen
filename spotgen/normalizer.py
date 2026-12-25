"""Нормализация: свободный текст -> строгий вход, с проверкой цитат кодом."""
from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass
from pathlib import Path

from . import config, prompts
from .errors import Issue, SpotgenError
from .knowledge import Knowledge, empty_dir
from .llm import LlmClient, LlmRequest
from .llm_schemas import NORMALIZER_SCHEMA
from .timeline import log_moment
from .world import read_json_object

SYSTEM = "Ты — нормализатор описаний ситуаций спортивной мафии. Не придумывай фактов."
SPLIT_DESCRIPTION = (
    "в день 1 стол пилит двоих 5:5 и оставляет обоих либо поднимает и выводит обоих; один из пары — 1-й игрок (вторым может быть и 10-й); "
    "`decidedBy` — 1, если пару попросил 1-й, или 10, если её выбрал 10-й. Если текст не говорит этого "
    "словами, выведи по смыслу (кто хотел эту пару) и процитируй это место."
)
ROLE_WORDS = {"don": ("дон",), "sheriff": ("шериф",), "mafia": ("мафи", "чёрн", "черн")}
COLOR_WORDS = ("красн", "крас", "чёрн", "черн", "шериф")
LIFT_WORDS = ("подъ", "подн")
EVENT_FIELDS = {
    "split": ("type", "day", "seats", "decidedBy"),
    "nomination": ("type", "day", "by", "target"),
    "vote": ("type", "day", "ballots"),
    "eliminated": ("type", "day", "seat", "how"),
    "killed": ("type", "night", "seat"),
    "miss": ("type", "night"),
    "bestMove": ("type", "night", "by", "seats"),
}


@dataclass(frozen=True)
class RawInput:
    kind: str  # "strict" | "text"
    data: dict | None
    text: str


def load_input(path: str, role: str | None) -> RawInput:
    file = Path(path)
    if not file.is_file():
        raise SpotgenError.of("INPUT_NOT_FOUND", f"Файл не найден: {path}")
    if file.stat().st_size > config.MAX_INPUT_BYTES:
        raise SpotgenError.of("INPUT_TOO_LARGE", f"Файл больше {config.MAX_INPUT_BYTES} байт: {path}")
    text = file.read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        if text.lstrip().startswith("{"):
            raise SpotgenError.of("INPUT_JSON", "Файл начинается с «{», но это не корректный JSON", path)
        if role is None:
            raise SpotgenError.of("ROLE_REQUIRED", "Для текстового входа нужен --role")
        return RawInput("text", None, text)
    if not isinstance(data, dict):
        raise SpotgenError.of("INPUT_JSON", "Ожидался JSON-объект", path)
    return RawInput("strict", read_json_object(path), text)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def _has_number(quote: str, number: int) -> bool:
    return re.search(rf"(?<!\d){number}(?!\d)", quote) is not None


def _near(quote: str, seat: int, words: tuple[str, ...], gap: int) -> bool:
    """Номер места и слово роли/цвета рядом друг с другом, без чужих цифр и границ предложений."""
    low = quote.casefold()
    alt = "|".join(re.escape(w) for w in words)
    between = rf"(?:[\s,;:—–\-№\d]|и|игрок\w*|мест\w*|номер\w*|под|проверенн\w*|проверк\w*){{0,{gap}}}"
    num = rf"(?<!\d){seat}(?!\d)"
    return re.search(rf"{num}{between}(?:{alt})|(?:{alt})\w*{between}{num}", low) is not None


def _quote_ok(
    quote: str | None, source: str, numbers: list[int], words: tuple[str, ...] = (), gap: int = 10
) -> bool:
    if not quote or _norm(quote) not in _norm(source):
        return False
    if not all(_has_number(quote, n) for n in numbers):
        return False
    if not words:
        return True
    return any(_near(quote, n, words, gap) for n in numbers[:1])


FIRST_PERSON = re.compile(r"\b(мне|меня|мою|моей|мой|моя|мо[её]м|я)\b", re.IGNORECASE)


def _first_person_check(quote: str | None, source: str) -> bool:
    """Проверка героя в тексте записана от первого лица: «мне … с моей красной проверкой»."""
    if not quote or _norm(quote) not in _norm(source):
        return False
    return bool(FIRST_PERSON.search(quote)) and any(w in quote.casefold() for w in COLOR_WORDS)


def keep_checks(name: str, items: list[dict], text: str, dropped: list[str]) -> list[dict]:
    """Проверка держится на цитате: место (или ночь) названо, и в той же цитате есть слово цвета/шерифа.
    Близость слов не требуется: «проверил 4, а потом 3. Оба не шерифа» — одна фраза про оба места."""
    good = []
    for item in items:
        number = item["night"] if item["seat"] is None else item["seat"]
        quote = item.get("quote")
        colored = item["seat"] is None or any(w in (quote or "").casefold() for w in COLOR_WORDS)
        if colored and _quote_ok(quote, text, [number]):
            good.append(item)
        else:
            dropped.append(f"{name}: {json.dumps(item, ensure_ascii=False)}")
    return good


def _supported_lift(event: dict, text: str, dropped: list[str]) -> dict:
    """Голоса за подъём держатся на цитате. Пустой список на голосовании — «никто», только если
    цитата говорит о подъёме: модель может вернуть [] и там, где подъёма не было."""
    voters, quote = event.get("liftVoters"), event.get("liftQuote")
    if voters:
        if _quote_ok(quote, text, sorted(set(voters))):
            return event
        dropped.append(f"голоса за подъём: {voters}")
        return {**event, "liftVoters": None}
    about_lift = _quote_ok(quote, text, []) and any(w in quote.casefold() for w in LIFT_WORDS)
    if event["type"] == "vote" and voters is not None and not about_lift:
        return {**event, "liftVoters": None}
    return event


def drop_unsupported(data: dict, text: str) -> tuple[dict, list[str]]:
    """Удаляет записи без подтверждающей цитаты; голосование без цитаты теряет бюллетень."""
    out = copy.deepcopy(data)
    dropped: list[str] = []

    def keep(name, items, numbers, words=(), gap=10):
        good = []
        for item in items:
            nums = numbers(item)
            w = words(item) if callable(words) else words
            if _quote_ok(item.get("quote"), text, nums, w, gap):
                good.append(item)
            else:
                dropped.append(f"{name}: {json.dumps(item, ensure_ascii=False)}")
        return good

    out["trueRoles"] = keep(
        "trueRoles", out["trueRoles"], lambda i: [i["seat"]], lambda i: ROLE_WORDS[i["role"]]
    )
    hero = out.get("heroSeat")
    for key in ("sheriffChecks", "donChecks"):
        about_hero = [i for i in out[key] if i["seat"] == hero and _first_person_check(i.get("quote"), text)]
        rest = [i for i in out[key] if i not in about_hero]
        out[key] = about_hero + keep_checks(key, rest, text, dropped)
    out["agreement"] = keep(
        "agreement", out["agreement"], lambda i: [i["night"]] if i["seat"] is None else [i["seat"]],
        lambda i: () if i["seat"] is None else ("договор", "договаривались", "стреля"), gap=25,
    )
    out["tableFacts"] = keep("tableFacts", out["tableFacts"], lambda i: [])
    events = []
    for e in out["events"]:
        if e["type"] == "split":
            seats = e.get("seats") or []
            if e.get("decidedBy") not in (1, 10) or len(seats) != 2 or not _quote_ok(e.get("quote"), text, seats):
                dropped.append(f"split: {json.dumps(e, ensure_ascii=False)}")
                continue
            e = _supported_lift(e, text, dropped)
        if e["type"] == "vote":
            e = _supported_lift(e, text, dropped)
        if e["type"] == "vote" and e.get("allTarget") is not None:
            numbers = [e["allTarget"], *(e.get("allExcept") or [])]
            if not (_quote_ok(e.get("quote"), text, numbers) and "кроме" in (e.get("quote") or "").casefold()):
                dropped.append(f"vote «все кроме» день {e.get('day')}")
                e = {**e, "allTarget": None, "allExcept": None}
        if e["type"] == "vote" and e.get("ballots") is not None:
            numbers = [n for b in e["ballots"] for n in [b["target"], *b["voters"]]]
            if not _quote_ok(e.get("quote"), text, sorted(set(numbers))):
                dropped.append(f"vote ballots day {e.get('day')}")
                e = {**e, "ballots": None}
        events.append(e)
    out["events"] = events
    return out, dropped


SUB_ORDER = {"nomination": 1, "vote": 2, "split": 2, "eliminated": 3}


def _event_key(event: dict) -> int:
    """Хронологический ключ, как в scripts/lib/integrity.js: день N < ночь N < день N+1."""
    if "day" in event:
        return event["day"] * 20 + SUB_ORDER.get(event["type"], 0)
    return event["night"] * 20 + 11


def _guess_phase(log: list[dict]) -> dict | None:
    """Фаза по последнему событию: после ночи — речи следующего дня, после дневного ухода — ночь."""
    if not log:
        return None
    last = log[-1]
    if last["type"] in ("killed", "miss"):
        return {"period": "day", "number": last["night"] + 1, "stage": "speeches"}
    if last["type"] == "eliminated":
        return {"period": "night", "number": last["day"], "stage": "night"}
    return None


def derive_seats(events: list[dict]) -> list[dict]:
    """Статусы мест выводятся из лога: убит, выведен голосованием, иначе жив."""
    out = {n: "alive" for n in range(1, 11)}
    for e in events:
        if e["type"] == "killed":
            out[e["seat"]] = "killed"
        elif e["type"] == "eliminated":
            out[e["seat"]] = "removed" if e.get("how") == "removed" else "voted"
    return [{"n": n, "status": status} for n, status in out.items()]


def valid_inferred(event: dict, alive: list[int]) -> bool:
    """Выведенный бюллетень: каждое живое место ровно раз, цель — выставленная в бюллетене, голоса не пустые."""
    ballots = event.get("inferred")
    if not ballots or event.get("allTarget") is None:
        return False
    voters = [v for b in ballots for v in b["voters"]]
    if sorted(voters) != sorted(alive) or any(not b["voters"] for b in ballots):
        return False
    main = next((b for b in ballots if b["target"] == event["allTarget"]), None)
    if main is None:
        return False
    excepted = set(event.get("allExcept") or [])
    others = {v for b in ballots if b is not main for v in b["voters"]}
    return excepted <= others | {event["allTarget"]} and all(
        v in main["voters"] or v in excepted or v == event["allTarget"] for v in alive if v not in others
    )


def _lift_to_last_round(log: list[dict]) -> None:
    """Голоса за подъём пишутся в последнем голосовании дня, даже если модель поставила их раньше."""
    days: dict[int, list[dict]] = {}
    for event in log:
        if event["type"] == "vote":
            days.setdefault(event["day"], []).append(event)
    for rounds in days.values():
        named = [e.pop("liftVoters") for e in rounds if "liftVoters" in e]
        if named:
            rounds[-1]["liftVoters"] = named[-1]


def to_strict(data: dict, role: str, notes: list[str] | None = None) -> dict:
    """Плоский ответ модели -> строгий вход. Голосование без бюллетеня остаётся с ballots=None."""
    publicLog = []
    for e in data["events"]:
        fields = EVENT_FIELDS[e["type"]]
        if any(e.get(f) is None for f in fields if f != "ballots"):
            continue
        entry = {f: e[f] for f in fields}
        if e["type"] == "split" and e.get("liftVoters"):
            entry["liftVoters"] = sorted(set(e["liftVoters"]))
        if e["type"] == "vote" and e.get("liftVoters") is not None:
            entry["liftVoters"] = sorted(set(e["liftVoters"]))
        publicLog.append(entry)
    publicLog.sort(key=_event_key)
    _lift_to_last_round(publicLog)
    for strict_event, source in zip(publicLog, _vote_sources(data["events"], publicLog)):
        if source is None:
            continue
        alive = _alive_at_day(publicLog, source["day"])
        if valid_inferred(source, alive):
            strict_event["ballots"] = [dict(b) for b in source["inferred"]]
            if notes is not None:
                moved = "; ".join(f"{b['target']}: {b['voters']}" for b in source["inferred"])
                notes.append(f"День {source['day']}: голоса выведены из контекста ({moved}). Основание: {source.get('inferredReason')}")
        else:
            strict_event["_partial"] = _partial_ballot(source, publicLog)
    tags = [
        {"day": t["day"], "speaker": t["speaker"], "tag": t["tag"], **({"args": t["args"]} if t.get("args") else {})}
        for t in data["speechTags"]
    ]
    question = data["question"]
    if question is not None:
        question = {k: v for k, v in question.items() if v is not None}
    phase = data["phase"] or _guess_phase(publicLog)
    moment = log_moment(publicLog, phase)[0] if phase else None
    question = fit_question(question, phase, role, notes, moment)
    situation = {
        "phase": phase,
        "seats": derive_seats(publicLog),
        "hero": {"seat": data["heroSeat"], "role": role},
        "publicLog": publicLog, "speechTags": tags,
        **({"criticalRound": data["criticalRound"]} if data["criticalRound"] is not None else {}),
        **({"question": question} if question else {}),
    }
    world: dict = {}
    if data["trueRoles"]:
        world["trueRoles"] = [{"seat": r["seat"], "role": r["role"]} for r in data["trueRoles"]]
    for key in ("sheriffChecks", "donChecks"):
        if data[key]:
            world[key] = [{k: c[k] for k in ("night", "seat", "result")} for c in data[key]]
    if data["agreement"]:
        world["agreement"] = [{"night": a["night"], "seat": a["seat"]} for a in data["agreement"]]
    if data["tableFacts"]:
        world["tableFacts"] = [f["text"] for f in data["tableFacts"]]
    return {
        **({"topic": data["topic"]} if data["topic"] else {}),
        "situation": situation,
        **({"world": world} if world else {}),
    }


def fit_question(
    question: dict | None, phase: dict | None, role: str, notes: list[str] | None, moment: str | None = None
) -> dict | None:
    """Тип вопроса, который не поддержан в фазе (например «vote» на речах), заменяется на `free`:
    текст вопроса остаётся, а решать, как сыграть, всё равно герою."""
    from .preflight import SUPPORT

    if moment == "lift" and question is not None and question["type"] == "vote":
        if notes is not None:
            notes.append("Идёт голосование за подъём: вопрос vote заменён на free")
        return {**question, "type": "free"}
    if question is None or phase is None or question["type"] not in SUPPORT:
        return question
    roles, period, stages = SUPPORT[question["type"]]
    if (roles is None or role in roles) and phase["period"] == period and phase["stage"] in stages:
        return question
    if not (phase["period"] == "day" or role in ("sheriff", "mafia", "don")):
        return question
    if notes is not None:
        notes.append(
            f"Вопрос {question['type']} не подходит фазе {phase['period']}/{phase['stage']}: заменён на free"
        )
    return {**question, "type": "free"}


def _vote_sources(events: list[dict], log: list[dict]) -> list[dict | None]:
    """Для каждого события лога — исходное событие «все кроме», если оно такое.
    Круги одного дня сопоставляются по порядку."""
    pending = [e for e in events if e["type"] == "vote" and e.get("ballots") is None]
    out = []
    for event in log:
        match = None
        if event["type"] == "vote" and event.get("ballots") is None:
            match = next((p for p in pending if p["day"] == event["day"]), None)
        if match is not None:
            pending.remove(match)
        out.append(match if match and match.get("allTarget") is not None else None)
    return out


def _alive_at_day(log: list[dict], day: int) -> list[int]:
    gone = {e["seat"] for e in log if (e["type"] == "eliminated" and e["day"] < day) or (e["type"] == "killed" and e["night"] < day)}
    return [n for n in range(1, 11) if n not in gone]


def _partial_ballot(source: dict, log: list[dict]) -> dict:
    excepted = sorted(set(source.get("allExcept") or []))
    voters = [n for n in _alive_at_day(log, source["day"]) if n not in excepted]
    return {"target": source["allTarget"], "voters": voters, "missing": excepted}


def unresolved_votes(strict: dict) -> list[int]:
    return [
        e["day"] for e in strict["situation"]["publicLog"]
        if e["type"] == "vote" and e.get("ballots") is None
    ]


def _fixable_issues(data: dict) -> tuple[Issue, ...]:
    tags = {t["id"]: t["args"] for t in json.loads(config.TAGS_FILE.read_text(encoding="utf-8"))["tags"]}
    issues = []
    for t in data["speechTags"]:
        kind = tags.get(t["tag"])
        count = len(t.get("args") or [])
        if kind is None:
            issues.append(Issue("UNKNOWN_TAG", f"Неизвестный тег {t['tag']}"))
        elif (kind == "none" and count) or (kind == "seat" and count != 1) or (kind == "pair" and count != 2) or (kind == "list" and count < 1):
            issues.append(Issue("TAG_ARGS", f"Тег {t['tag']}: неверное число аргументов ({count})"))
    last = 0
    for e in data["events"]:
        stamp = (e.get("day") or e.get("night") or 0) * 2 + (1 if e.get("night") else 0)
        lift = e["type"] == "eliminated" and e.get("how") == "voted"
        if e["type"] != "split" and not lift and e.get("day") == 1:
            issues.append(Issue("DAY1_EVENT", "В день 1 допустимы только split и уход обоих из пары"))
        if stamp < last:
            issues.append(Issue("LOG_ORDER", f"Событие {e['type']} нарушает хронологию"))
        last = max(last, stamp)
    return tuple(issues)


def normalize(
    text: str, role: str, client: LlmClient, knowledge: Knowledge, model: str | None = None
) -> tuple[dict, list[str]]:
    tags = json.loads(config.TAGS_FILE.read_text(encoding="utf-8"))["tags"]
    topics = json.loads(config.TOPICS_FILE.read_text(encoding="utf-8"))["topics"]
    user = prompts.render(
        "normalizer",
        common=prompts.common_block(knowledge.rules_core),
        role=role,
        tags="\n".join(f"- {t['id']} (аргументы: {t['args']}): {t['text']}" for t in tags),
        topics=", ".join(t["slug"] for t in topics if t["role"] == role),
        split_description=SPLIT_DESCRIPTION,
        source=f"<данные имя=\"source\">\n{text}\n</данные>",
        previous_errors="",
    )
    with empty_dir() as cwd:
        request = LlmRequest(
            "normalizer", model or config.MODEL_NORMALIZER, SYSTEM, user, NORMALIZER_SCHEMA, cwd
        )
        result = client.call(request, _fixable_issues)
    cleaned, dropped = drop_unsupported(result.data, text)
    notes: list[str] = []
    strict = to_strict(cleaned, role, notes)
    return strict, dropped + [f"ВЫВЕДЕНО: {n}" for n in notes]
