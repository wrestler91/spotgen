"""Модель веб-формы: форма <-> строгий вход, проверка с привязкой к полям формы."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

from jsonschema import Draft7Validator

from . import config
from .completeness import MissingItem
from .errors import Issue, SpotgenError
from .normalizer import derive_seats
from .preflight import SUPPORT, preflight
from .world import parse_world

SEAT = {"type": "integer", "minimum": 1, "maximum": 10}
SEAT_OR_NULL = {"anyOf": [SEAT, {"type": "null"}]}
DEFAULT_QUESTION_TEXT = {
    "vote": "В кого голосуете?", "nominate": "Кого выставляете?", "shoot": "Кого стреляете этой ночью?",
    "check": "Кого проверяете этой ночью?", "free": "Как сыграете?",
}
FREE_NIGHT_ROLES = ("sheriff", "mafia", "don")
DAY_STAGES = ("speeches", "nomination", "vote")
QUESTION_TYPES = ("vote", "nominate", "shoot", "check", "free")
MISSING_PATHS = {
    "topic": "topic", "situation.question": "question", "situation.publicLog": "split",
    "world.trueRoles": "trueRoles", "world.sheriffChecks": "sheriffChecks",
    "world.donChecks": "donChecks", "world.agreement": "agreement",
}
QUESTION_CODES = frozenset({"QUESTION_UNSUPPORTED", "TOO_FEW_TARGETS", "LEAK_ROLE", "LEAK_ROLE_WEAK", "AGREEMENT_NOT_IN_HINT"})
# Поля, без которых строгий вход не собрать: пока их нет, preflight не запускается.
STRUCTURAL = ("heroSeat", "decision", "split")
LIFT_MAJORITY = 6  # больше половины стола из 10, как FIRST_DAY_LIFT в scripts/lib/integrity.js


def _obj(properties: dict, required: tuple[str, ...] = ()) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(required), "properties": properties}


def _nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


_CHECK = lambda results: _obj(  # noqa: E731
    {"night": {"type": "integer", "minimum": 1}, "seat": SEAT_OR_NULL, "result": {"enum": results}},
    ("night", "seat", "result"),
)
_BALLOT = _obj({"target": SEAT, "voters": {"type": "array", "items": SEAT}}, ("target", "voters"))

FORM_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    **_obj({
        "heroSeat": SEAT_OR_NULL,
        "expectedRole": _nullable({"enum": list(config.ROLES)}),
        "trueRoles": _obj({"sheriff": SEAT_OR_NULL, "don": SEAT_OR_NULL,
                           "mafia": {"type": "array", "items": SEAT, "maxItems": 2}}),
        "topic": _nullable({"type": "string"}),
        "decision": _nullable(_obj({
            "period": {"enum": ["day", "night"]},
            "number": {"type": "integer", "minimum": 1, "maximum": 20},
            "stage": {"enum": [*DAY_STAGES, "night"]},
        }, ("period", "number", "stage"))),
        "question": _nullable(_obj({
            "type": {"enum": list(QUESTION_TYPES)}, "text": {"type": "string"},
            "hint": {"type": "string"}, "focusSeats": {"type": "array", "items": SEAT, "uniqueItems": True},
        }, ("type", "text"))),
        "criticalRound": _nullable({"type": "boolean"}),
        "split": _nullable(_obj({
            "partner": {"type": "integer", "minimum": 2, "maximum": 10}, "decidedBy": {"enum": [1, 10]},
            "lifted": {"type": "boolean"},
            "voters": {"type": "array", "items": SEAT, "uniqueItems": True},
        }, ("partner", "decidedBy"))),
        "days": {"type": "array", "items": _obj({
            "day": {"type": "integer", "minimum": 2, "maximum": 20},
            "nominations": {"type": "array", "items": _obj({"by": SEAT, "target": SEAT}, ("by", "target"))},
            "votes": {"type": "array", "items": {"type": "array", "items": _BALLOT}},
            "eliminated": {"type": "array", "items": _obj(
                {"seat": SEAT, "how": {"enum": ["voted", "removed"]}}, ("seat", "how"))},
        }, ("day",))},
        "nights": {"type": "array", "items": _obj({
            "night": {"type": "integer", "minimum": 1, "maximum": 20},
            "outcome": _nullable({"enum": ["killed", "miss"]}),
            "seat": SEAT_OR_NULL,
            "bestMove": _nullable(_obj({"seats": {"type": "array", "items": SEAT, "minItems": 1, "maxItems": 3}}, ("seats",))),
        }, ("night",))},
        "sheriffChecks": {"type": "array", "items": _CHECK(["red", "black"])},
        "donChecks": {"type": "array", "items": _CHECK(["sheriff", "notSheriff"])},
        "agreement": {"type": "array", "items": _obj(
            {"night": {"type": "integer", "minimum": 1}, "seat": SEAT_OR_NULL}, ("night", "seat"))},
        "speechTags": {"type": "array", "items": _obj({
            "day": {"type": "integer", "minimum": 1}, "speaker": SEAT, "tag": {"type": "string", "minLength": 1},
            "args": {"type": "array", "items": SEAT},
        }, ("day", "speaker", "tag"))},
        "tableFacts": {"type": "array", "items": {"type": "string", "minLength": 1}},
        "fouls": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 0, "maximum": 4}},
    }),
}


@dataclass(frozen=True)
class FieldIssue:
    field: str
    code: str
    message: str
    example: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class FormCheck:
    strict: dict | None
    missing: tuple[FieldIssue, ...]
    errors: tuple[FieldIssue, ...]
    warnings: tuple[FieldIssue, ...]

    @property
    def ok(self) -> bool:
        return not self.missing and not self.errors

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "missing": [i.to_dict() for i in self.missing],
            "errors": [i.to_dict() for i in self.errors],
            "warnings": [i.to_dict() for i in self.warnings],
        }


# --- форма -> строгий вход -------------------------------------------------------------

def hero_role(form: dict) -> str | None:
    seat = form.get("heroSeat")
    if seat is None:
        return None
    roles = form.get("trueRoles") or {}
    if roles.get("sheriff") == seat:
        return "sheriff"
    if roles.get("don") == seat:
        return "don"
    if seat in (roles.get("mafia") or ()):
        return "mafia"
    return "peaceful"


def _by_number(items: list[dict] | None, key: str) -> dict[int, dict]:
    return {item[key]: item for item in items or ()}


def _night_events(night: dict) -> list[dict]:
    number, outcome = night["night"], night.get("outcome")
    if outcome == "killed" and night.get("seat") is not None:
        events = [{"type": "killed", "night": number, "seat": night["seat"]}]
        best = night.get("bestMove")
        if best:
            events.append({"type": "bestMove", "night": number, "by": night["seat"], "seats": list(best["seats"])})
        return events
    if outcome == "miss":
        return [{"type": "miss", "night": number}]
    return []


def _day_events(day: dict) -> list[dict]:
    number = day["day"]
    events = [{"type": "nomination", "day": number, "by": n["by"], "target": n["target"]}
              for n in day.get("nominations") or ()]
    events += [
        {"type": "vote", "day": number, "ballots": [{"target": b["target"], "voters": list(b["voters"])} for b in rnd]}
        for rnd in day.get("votes") or () if rnd
    ]
    events += [{"type": "eliminated", "day": number, "seat": e["seat"], "how": e["how"]}
               for e in day.get("eliminated") or ()]
    return events


def _public_log(form: dict) -> list[dict]:
    log: list[dict] = []
    split = form.get("split")
    if split:
        pair = sorted([1, split["partner"]])
        event = {"type": "split", "day": 1, "seats": pair, "decidedBy": split["decidedBy"]}
        if split.get("voters"):
            event["liftVoters"] = sorted(split["voters"])
        log.append(event)
        if split.get("lifted"):
            log += [{"type": "eliminated", "day": 1, "seat": seat, "how": "voted"} for seat in pair]
    nights, days = _by_number(form.get("nights"), "night"), _by_number(form.get("days"), "day")
    for k in range(1, max([*nights, *(d - 1 for d in days), 0]) + 1):
        if k in nights:
            log += _night_events(nights[k])
        if k + 1 in days:
            log += _day_events(days[k + 1])
    return log


def _seats(log: list[dict], fouls: dict | None) -> list[dict]:
    seats = derive_seats(log)
    for seat in seats:
        count = (fouls or {}).get(str(seat["n"]))
        if count is not None:
            seat["fouls"] = count
    return seats


def _true_roles(form: dict) -> list[dict]:
    roles = form.get("trueRoles") or {}
    out = [{"seat": roles[r], "role": r} for r in ("sheriff", "don") if roles.get(r) is not None]
    return out + [{"seat": s, "role": "mafia"} for s in roles.get("mafia") or ()]


def _question(question: dict) -> dict:
    out = {"type": question["type"], "text": question["text"]}
    if question.get("hint"):
        out["hint"] = question["hint"]
    if question.get("focusSeats"):
        out["focusSeats"] = list(question["focusSeats"])
    return out


def form_to_strict(form: dict) -> dict:
    log = _public_log(form)
    situation: dict = {
        "phase": dict(form["decision"]),
        "seats": _seats(log, form.get("fouls")),
        "hero": {"seat": form["heroSeat"], "role": hero_role(form)},
        "publicLog": log,
        "speechTags": [
            {"day": t["day"], "speaker": t["speaker"], "tag": t["tag"], **({"args": list(t["args"])} if t.get("args") else {})}
            for t in form.get("speechTags") or ()
        ],
    }
    if form.get("criticalRound") is not None:
        situation["criticalRound"] = form["criticalRound"]
    if form.get("question"):
        situation["question"] = _question(form["question"])
    world: dict = {}
    if roles := _true_roles(form):
        world["trueRoles"] = roles
    for key in ("sheriffChecks", "donChecks", "agreement"):
        if form.get(key):
            world[key] = [dict(item) for item in form[key]]
    if form.get("tableFacts"):
        world["tableFacts"] = list(form["tableFacts"])
    return {
        **({"topic": form["topic"]} if form.get("topic") else {}),
        "situation": situation,
        **({"world": world} if world else {}),
    }


# --- строгий вход -> форма -------------------------------------------------------------

def _roles_form(true_roles: list[dict]) -> dict:
    by_role = {r: [e["seat"] for e in true_roles if e["role"] == r] for r in ("sheriff", "don", "mafia")}
    return {"sheriff": (by_role["sheriff"] or [None])[0], "don": (by_role["don"] or [None])[0], "mafia": by_role["mafia"]}


def _vote_round(event: dict, notes: list[str]) -> list[dict]:
    ballots = event.get("ballots")
    if ballots is not None:
        return [{"target": b["target"], "voters": list(b["voters"])} for b in ballots]
    notes.append(f"День {event['day']}: голоса не названы — заполни бюллетени")
    partial = event.get("_partial")
    if partial:
        notes.append(
            f"День {event['day']}: предварительно {partial['target']}: {partial['voters']}, "
            f"не названы {partial['missing']}"
        )
    return []


def strict_to_form(strict: dict, expected_role: str | None = None) -> tuple[dict, tuple[str, ...]]:
    sit, world = strict["situation"], strict.get("world") or {}
    notes: list[str] = []
    days: dict[int, dict] = {}
    nights: dict[int, dict] = {}
    split = None
    lifted: set[int] = set()
    day_of = lambda n: days.setdefault(n, {"day": n, "nominations": [], "votes": [], "eliminated": []})  # noqa: E731
    for e in sit["publicLog"]:
        kind = e["type"]
        if kind == "split":
            partner = next((s for s in e["seats"] if s != 1), e["seats"][-1])
            split = {"partner": partner, "decidedBy": e["decidedBy"]}
            if e.get("liftVoters"):
                split["voters"] = list(e["liftVoters"])
        elif kind in ("killed", "miss"):
            nights.setdefault(e["night"], {"night": e["night"]}).update(
                outcome=kind, seat=e.get("seat"))
        elif kind == "bestMove":
            nights.setdefault(e["night"], {"night": e["night"]})["bestMove"] = {"seats": list(e["seats"])}
        elif kind == "nomination":
            day_of(e["day"])["nominations"].append({"by": e["by"], "target": e["target"]})
        elif kind == "vote":
            day_of(e["day"])["votes"].append(_vote_round(e, notes))
        elif kind == "eliminated" and e["day"] == 1:
            lifted.add(e["seat"])
        elif kind == "eliminated":
            day_of(e["day"])["eliminated"].append({"seat": e["seat"], "how": e["how"]})
    if split and {1, split["partner"]} <= lifted:
        split = {**split, "lifted": True}
    question = sit.get("question")
    form = {
        "heroSeat": sit["hero"]["seat"],
        "expectedRole": expected_role,
        "trueRoles": _roles_form(world.get("trueRoles") or []),
        "topic": strict.get("topic"),
        "decision": sit.get("phase"),
        "question": {k: v for k, v in question.items() if k in ("type", "text", "hint", "focusSeats")} if question else None,
        "criticalRound": sit.get("criticalRound"),
        "split": split,
        "days": [days[k] for k in sorted(days)],
        "nights": [nights[k] for k in sorted(nights)],
        "sheriffChecks": [dict(c) for c in world.get("sheriffChecks") or ()],
        "donChecks": [dict(c) for c in world.get("donChecks") or ()],
        "agreement": [dict(a) for a in world.get("agreement") or ()],
        "speechTags": [dict(t) for t in sit.get("speechTags") or ()],
        "tableFacts": list(world.get("tableFacts") or ()),
        "fouls": {str(s["n"]): s["fouls"] for s in sit.get("seats") or () if s.get("fouls")},
    }
    return form, tuple(notes)


# --- проверка --------------------------------------------------------------------------

def _issue(field: str, code: str, message: str, example: str = "") -> FieldIssue:
    return FieldIssue(field, code, message, example)


def _missing(field: str, message: str, example: str = "") -> FieldIssue:
    return _issue(field, "FORM_MISSING", message, example)


def _schema_errors(form: dict) -> list[FieldIssue]:
    found = sorted(Draft7Validator(FORM_SCHEMA).iter_errors(form), key=lambda e: list(e.path))
    return [
        _issue(str(e.path[0]) if e.path else "form", "FORM_SCHEMA", f"/{'/'.join(map(str, e.path))}: {e.message}"[:300])
        for e in found
    ]


def _required_range(decision: dict) -> tuple[range, range]:
    """(обязательные дни, обязательные ночи) для момента решения."""
    number = decision["number"]
    if decision["period"] == "day":
        return range(2, number), range(1, number)
    return range(2, number + 1), range(1, number)


def _day_gaps(day: dict | None, number: int) -> list[FieldIssue]:
    gaps = []
    if not (day and day.get("nominations")):
        gaps.append(_missing(f"days.{number}.nominations", f"День {number}: не указаны выставления", "2>5"))
    rounds = (day or {}).get("votes") or []
    if not rounds or any(not rnd for rnd in rounds):
        gaps.append(_missing(f"days.{number}.votes", f"День {number}: не указаны голоса", "5: 2, 3, 8"))
    return gaps


def _night_gaps(night: dict | None, number: int) -> list[FieldIssue]:
    outcome = (night or {}).get("outcome")
    if outcome is None or (outcome == "killed" and night.get("seat") is None):
        return [_missing(f"nights.{number}", f"Ночь {number}: не указан итог (убит или промах)", "убит 4")]
    return []


def _form_missing(form: dict) -> list[FieldIssue]:
    gaps = []
    if form.get("heroSeat") is None:
        gaps.append(_missing("heroSeat", "Не указано место героя", "5"))
    roles = form.get("trueRoles") or {}
    for key, label in (("sheriff", "шерифа"), ("don", "дона")):
        if roles.get(key) is None:
            gaps.append(_missing("trueRoles", f"Не указано место {label}", "5"))
    if len(roles.get("mafia") or ()) < 2:
        gaps.append(_missing("trueRoles", "Нужны места двух мафий", "6, 7"))
    if not form.get("topic"):
        gaps.append(_missing("topic", "Не выбрана тема", "math-win"))
    question = form.get("question")
    if not question or not question.get("text", "").strip():
        gaps.append(_missing("question", "Нет вопроса спота (тип и текст)", "check: Кого проверяете этой ночью?"))
    if not form.get("split"):
        gaps.append(_missing("split", "Нет попила дня 1: кто с 1-м и кто решил (1 или 10)", "1 и 5, решил 10"))
    decision = form.get("decision")
    if not decision:
        gaps.append(_missing("decision", "Не указан момент решения", "ночь 3"))
        return gaps
    days, nights = _by_number(form.get("days"), "day"), _by_number(form.get("nights"), "night")
    need_days, need_nights = _required_range(decision)
    for number in need_days:
        gaps += _day_gaps(days.get(number), number)
    for number in need_nights:
        gaps += _night_gaps(nights.get(number), number)
    asks_vote = (question or {}).get("type") == "vote"
    if decision["period"] == "day" and (decision["stage"] == "vote" or asks_vote):
        today = days.get(decision["number"])
        if not (today and today.get("nominations")):
            gaps.append(_missing(f"days.{decision['number']}.nominations", f"День {decision['number']}: не указаны выставления", "2>5"))
    return gaps


def _has_content(item: dict | None) -> bool:
    if not item:
        return False
    return any(item.get(k) for k in ("nominations", "votes", "eliminated", "outcome"))


def _lift_errors(split: dict | None) -> list[FieldIssue]:
    if not split:
        return []
    lifted, votes = bool(split.get("lifted")), len(split.get("voters") or ())
    if lifted and votes < LIFT_MAJORITY:
        return [_issue("split", "LIFT_VOTES", f"Пара поднята: отметь не меньше {LIFT_MAJORITY} голосов за подъём")]
    if not lifted and votes >= LIFT_MAJORITY:
        return [_issue("split", "LIFT_VOTES", f"За подъём {votes} голосов — это большинство: отметь, что пару подняли")]
    return []


def _form_errors(form: dict) -> list[FieldIssue]:
    errors = _lift_errors(form.get("split"))
    nights = _by_number(form.get("nights"), "night")
    if (nights.get(1) or {}).get("outcome") == "miss":
        errors.append(_issue("nights.1", "FIRST_NIGHT_MISS", "Промах в ночь 1 не используется: нужен убитый"))
    decision = form.get("decision")
    if decision:
        last_day = decision["number"]
        for number, day in _by_number(form.get("days"), "day").items():
            late = number > last_day or (
                number == last_day and decision["period"] == "day"
                and (day.get("eliminated") or (decision["stage"] != "vote" and day.get("votes")))
            )
            if late and _has_content(day):
                errors.append(_issue(f"days.{number}", "FORM_AFTER_DECISION", f"День {number} идёт после момента решения"))
        for number, night in nights.items():
            if number >= decision["number"] and _has_content(night):
                errors.append(_issue(f"nights.{number}", "FORM_AFTER_DECISION", f"Ночь {number} идёт после момента решения"))
    expected = form.get("expectedRole")
    if expected and hero_role(form) not in (None, expected):
        errors.append(_issue(
            "trueRoles", "ROLE_MISMATCH",
            f"Выбрана роль «{expected}», но по местам в trueRoles герой — «{hero_role(form)}»",
        ))
    return errors


def _map_missing(item: MissingItem) -> FieldIssue:
    if item.path.startswith("situation.nominations."):
        return _missing(f"days.{item.path.rsplit('.', 1)[1]}.nominations", item.message, item.example)
    return _missing(MISSING_PATHS.get(item.path, "form"), item.message, item.example)


def _map_issue(issue: Issue) -> FieldIssue:
    if issue.code == "FIRST_NIGHT_MISS":
        field = "nights.1"
    elif issue.code in QUESTION_CODES:
        field = "question"
    elif issue.code == "WORLD_INCONSISTENT":
        field = {"sheriff:": "sheriffChecks", "don:": "donChecks"}.get(issue.message.split(" ", 1)[0], "trueRoles")
    else:
        field = "form"
    return _issue(field, issue.code, issue.message)


def _dedupe(items: list[FieldIssue]) -> tuple[FieldIssue, ...]:
    seen, out = set(), []
    for item in items:
        if (item.field, item.message) not in seen:
            seen.add((item.field, item.message))
            out.append(item)
    return tuple(out)


def check_form(form: dict) -> FormCheck:
    errors = _schema_errors(form)
    if errors:
        return FormCheck(None, (), tuple(errors), ())
    missing = _form_missing(form)
    errors = _form_errors(form)
    structural = any(m.field in STRUCTURAL or m.field.startswith(("days.", "nights.")) for m in missing)
    if errors or structural:
        return FormCheck(None, _dedupe(missing), _dedupe(errors), ())
    strict = form_to_strict(form)
    try:
        pre = preflight(parse_world(strict))
    except SpotgenError as err:
        found = [_issue("form", i.code, i.message) for i in err.issues]
        return FormCheck(strict, _dedupe(missing), tuple(found), ())
    return FormCheck(
        strict,
        _dedupe(missing + [_map_missing(m) for m in pre.missing]),
        tuple(_map_issue(i) for i in pre.errors),
        tuple(_map_issue(i) for i in pre.warnings),
    )


# --- справочные данные для страницы ----------------------------------------------------

def question_types(role: str, period: str, stage: str) -> tuple[str, ...]:
    found = []
    for kind, (roles, need_period, stages) in SUPPORT.items():
        if (roles is None or role in roles) and period == need_period and stage in stages:
            found.append(kind)
    if period == "day" or role in FREE_NIGHT_ROLES:
        found.append("free")
    return tuple(found)


def _support_table() -> dict:
    return {
        f"{role}/{period}/{stage}": list(question_types(role, period, stage))
        for role in config.ROLES
        for period, stages in (("day", DAY_STAGES), ("night", ("night",)))
        for stage in stages
    }


def meta() -> dict:
    topics = json.loads(config.TOPICS_FILE.read_text(encoding="utf-8"))["topics"]
    tags = json.loads(config.TAGS_FILE.read_text(encoding="utf-8"))["tags"]
    return {
        "topics": [{k: t[k] for k in ("role", "slug", "title", "summary")} for t in topics],
        "tags": [{"id": t["id"], "args": t["args"], "text": t["text"]} for t in tags],
        "questionDefaults": DEFAULT_QUESTION_TEXT,
        "questionTypes": _support_table(),
        "roles": list(config.ROLES),
        "maxTextBytes": config.MAX_INPUT_BYTES,
    }
