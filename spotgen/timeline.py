"""Факты, выводимые из лога: кто жив, кто выставлен, кто говорил, допустимые цели."""
from __future__ import annotations

from dataclasses import dataclass

from .world import World

ALL_SEATS = tuple(range(1, 11))
# Подписи двух действий в вопросе о подъёме
LIFT_LABELS = ("За подъём", "Против подъёма")


def alive_in_log(log, day: int) -> tuple[int, ...]:
    """Живые места в начале дня `day` (до его итогов)."""
    gone = set()
    for e in log:
        if (e["type"] == "eliminated" and e["day"] < day) or (e["type"] == "killed" and e["night"] < day):
            gone.add(e["seat"])
    return tuple(n for n in ALL_SEATS if n not in gone)


def speakers_in_log(log, day: int) -> tuple[int, ...]:
    """Кто может говорить днём `day`: живые и убитый прошлой ночью (прощальная речь)."""
    farewell = {e["seat"] for e in log if e["type"] == "killed" and e["night"] == day - 1}
    return tuple(sorted(farewell | set(alive_in_log(log, day))))


def alive_at_day(world: World, day: int) -> tuple[int, ...]:
    return alive_in_log(world.public_log, day)


def living(world: World) -> tuple[int, ...]:
    return tuple(s["n"] for s in world.seats if s["status"] == "alive")


def current_day(world: World) -> int:
    number = world.phase["number"]
    return number if world.phase["period"] == "day" else number + 1


def nominees_today(world: World) -> tuple[int, ...]:
    if world.phase["period"] != "day":
        return ()
    alive = set(living(world))
    day = world.phase["number"]
    seen: list[int] = []
    for e in world.public_log:
        if e["type"] == "nomination" and e["day"] == day and e["target"] in alive and e["target"] not in seen:
            seen.append(e["target"])
    return tuple(seen)


def votes_needed(living_count: int) -> int:
    """Больше половины живых."""
    return living_count // 2 + 1


def leaders(ballots) -> tuple[int, ...]:
    top = max((len(b["voters"]) for b in ballots), default=0)
    return tuple(b["target"] for b in ballots if len(b["voters"]) == top)


@dataclass(frozen=True)
class VoteChain:
    step: str  # "round" | "lift" | "done"
    index: int  # номер круга (с нуля), который нужен или был последним
    tied: tuple[int, ...]
    out: tuple[int, ...]
    reason: str  # "" | "leader" | "lifted" | "stayed" | "whole-table"


def vote_chain(rounds, living, lift_voters=None) -> VoteChain:
    """Цепочка дня: голосование -> переголосование среди поделивших -> подъём."""
    living = sorted(living)
    tied: tuple[int, ...] = ()
    for i, ballots in enumerate(rounds):
        if sorted(v for b in ballots for v in b["voters"]) != living:
            return VoteChain("round", i, tied, (), "")
        top = leaders(ballots)
        if len(top) == 1:
            return VoteChain("done", i, tied, top, "leader")
        if set(top) == set(tied):
            if len(top) == len(living):
                return VoteChain("done", i, tied, (), "whole-table")
            if lift_voters is None:
                return VoteChain("lift", i, top, (), "")
            passed = len(lift_voters) >= votes_needed(len(living))
            return VoteChain("done", i, top, top if passed else (), "lifted" if passed else "stayed")
        tied = top
    return VoteChain("round", len(rounds), tied, (), "")


def log_moment(log, phase) -> tuple[str | None, VoteChain | None]:
    """Момент голосования дня решения: vote, revote, lift, closed или broken."""
    if phase["period"] != "day" or phase["stage"] != "vote":
        return None, None
    day = phase["number"]
    rounds = [e.get("ballots") for e in log if e["type"] == "vote" and e["day"] == day]
    if any(ballots is None for ballots in rounds):
        return None, None
    chain = vote_chain(rounds, alive_in_log(log, day))
    if not rounds:
        return "vote", chain
    if chain.step == "round":
        return ("revote" if chain.index == len(rounds) else "broken"), chain
    return ("lift" if chain.step == "lift" else "closed"), chain


def day_moment(world: World) -> str | None:
    return log_moment(world.public_log, world.phase)[0]


def vote_facts(world: World) -> dict | None:
    """Вычисленные факты переголосования и подъёма: их видят все агенты."""
    moment, chain = log_moment(world.public_log, world.phase)
    if moment not in ("revote", "lift"):
        return None
    count = len(alive_at_day(world, world.phase["number"]))
    facts = {"kind": moment, "candidates": list(chain.tied), "living": count}
    if moment == "lift":
        facts["votesNeeded"] = votes_needed(count)
    return facts


def vote_candidates(world: World) -> tuple[int, ...]:
    facts = vote_facts(world)
    return tuple(facts["candidates"]) if facts else nominees_today(world)


def speaking_order(world: World) -> tuple[int, ...]:
    """Порядок речей текущего дня (правило 4.4.2): день 1 с 1-го, дальше со следующего живого."""
    first = 1
    for day in range(2, current_day(world) + 1):
        alive = alive_at_day(world, day)
        later = [n for n in alive if n > first] or list(alive)
        first = later[0]
    alive = alive_at_day(world, current_day(world))
    return tuple([n for n in alive if n >= first] + [n for n in alive if n < first])


def spoken_today(world: World) -> frozenset[int]:
    """Кто уже говорил или выставлял сегодня. Порядок речей не используется: в споте
    часто говорят и места после героя."""
    if world.phase["period"] != "day":
        return frozenset()
    day = world.phase["number"]
    spoke = {t["speaker"] for t in world.speech_tags if t["day"] == day}
    spoke |= {e["by"] for e in world.public_log if e["type"] == "nomination" and e["day"] == day}
    return frozenset(spoke)


def legal_targets(world: World) -> tuple[int, ...]:
    kind = (world.question or {}).get("type")
    if kind == "vote":
        return vote_candidates(world)
    hero = world.hero["seat"]
    if kind == "check":  # ночью проверяют и выбывших
        return tuple(n for n in ALL_SEATS if n != hero)
    if kind in ("nominate", "shoot"):
        return tuple(n for n in living(world) if n != hero)
    return ()
