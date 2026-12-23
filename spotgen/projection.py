"""Контракт проекции: что из решений агентов видно герою и судье."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .errors import Issue, SpotgenError
from .timeline import day_moment, living, nominees_today, spoken_today, vote_candidates
from .world import World, role_at

STANCE_TAGS = ("accuses", "defends")
PROJECTED_FIELDS = ("nominate", "vote", "stance", "lift")
LIFT_VALUES = ("for", "against")


@dataclass(frozen=True)
class Horizon:
    nominate_seats: frozenset[int]
    stance_seats: frozenset[int]
    vote_seats: frozenset[int]
    vote_targets: frozenset[int] | None  # None — любое живое место
    lift_seats: frozenset[int] = frozenset()


def horizon(world: World) -> Horizon:
    alive = frozenset(living(world))
    period, stage = world.phase["period"], world.phase["stage"]
    if period == "night":
        return Horizon(frozenset(), alive, frozenset(), None)
    if stage == "vote":
        if day_moment(world) == "lift":
            return Horizon(frozenset(), frozenset(), frozenset(), None, alive)
        return Horizon(frozenset(), frozenset(), alive, frozenset(vote_candidates(world)))
    yet = alive - spoken_today(world)
    # вопрос «в кого голосовать» до голосования: цели — уже выставленные
    asks_vote = (world.question or {}).get("type") == "vote"
    return Horizon(yet, yet, alive, frozenset(nominees_today(world)) if asks_vote else None)


def allowed_fields(world: World, seat: int) -> frozenset[str]:
    h = horizon(world)
    fields = set()
    if seat in h.nominate_seats:
        fields.add("nominate")
    if seat in h.stance_seats:
        fields.add("stance")
    if seat in h.vote_seats:
        fields.add("vote")
    if seat in h.lift_seats:
        fields.add("lift")
    return frozenset(fields)


def _seat_or_null_ok(value: Any, allowed: frozenset[int]) -> bool:
    return value is None or (isinstance(value, int) and not isinstance(value, bool) and value in allowed)


def entry_issues(entry: Mapping, world: World) -> list[Issue]:
    seat = entry.get("seat")
    alive = frozenset(living(world))
    h = horizon(world)
    issues = []
    extra = set(entry) - {"seat", *allowed_fields(world, seat)}
    if extra:
        issues.append(Issue("PROJECTION_FIELD", f"Место {seat}: лишние поля {sorted(extra)}"))
    if "nominate" in entry and not _seat_or_null_ok(entry["nominate"], alive):
        issues.append(Issue("PROJECTION_VALUE", f"Место {seat}: nominate вне живых"))
    if "vote" in entry and not _seat_or_null_ok(entry["vote"], h.vote_targets or alive):
        issues.append(Issue("PROJECTION_VALUE", f"Место {seat}: vote вне допустимых целей"))
    if ("lift" in entry or seat in h.lift_seats) and entry.get("lift") not in LIFT_VALUES:
        issues.append(Issue("PROJECTION_VALUE", f"Место {seat}: lift должен быть for или against"))
    for s in entry.get("stance", []) if isinstance(entry.get("stance"), list) else []:
        if set(s) != {"tag", "seat"} or s["tag"] not in STANCE_TAGS or s["seat"] not in alive:
            issues.append(Issue("PROJECTION_VALUE", f"Место {seat}: недопустимый stance {s}"))
    if "stance" in entry and not isinstance(entry["stance"], list):
        issues.append(Issue("PROJECTION_VALUE", f"Место {seat}: stance не список"))
    return issues


def required_seats(world: World) -> tuple[int, ...]:
    hero = world.hero
    out = []
    for seat in living(world):
        if seat == hero["seat"]:
            continue
        if hero["role"] == "mafia" and role_at(world, seat) == "mafia":
            continue
        out.append(seat)
    return tuple(out)


def check_projection(entries: list[dict], world: World) -> tuple[Issue, ...]:
    issues = [i for e in entries for i in entry_issues(e, world)]
    seats = [e.get("seat") for e in entries]
    if sorted(seats) != sorted(required_seats(world)):
        issues.append(Issue("PROJECTION_GAP", f"Проекция покрывает места {sorted(seats)}, нужны {sorted(required_seats(world))}"))
    return tuple(issues)


def project(decisions: Mapping[str, list[dict]], world: World) -> tuple[dict, ...]:
    """decisions: роль -> записи publicBehavior по местам (с полем seat)."""
    required = set(required_seats(world))
    out = {}
    for role, entries in decisions.items():
        for e in entries:
            seat = e["seat"]
            if seat not in required or role_at(world, seat) != role:
                continue
            allowed = allowed_fields(world, seat)
            out[seat] = {"seat": seat, **{k: e[k] for k in PROJECTED_FIELDS if k in e and k in allowed}}
    result = tuple(out[s] for s in sorted(out))
    issues = check_projection(list(result), world)
    if issues:
        raise SpotgenError(*issues)
    return result
