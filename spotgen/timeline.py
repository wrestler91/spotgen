"""Факты, выводимые из лога: кто жив, кто выставлен, кто говорил, допустимые цели."""
from __future__ import annotations

from .world import World

ALL_SEATS = tuple(range(1, 11))


def _gone_before_day(world: World, day: int) -> set[int]:
    gone = set()
    for e in world.public_log:
        if (e["type"] == "eliminated" and e["day"] < day) or (e["type"] == "killed" and e["night"] < day):
            gone.add(e["seat"])
    return gone


def alive_at_day(world: World, day: int) -> tuple[int, ...]:
    gone = _gone_before_day(world, day)
    return tuple(n for n in ALL_SEATS if n not in gone)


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
        return nominees_today(world)
    if kind in ("nominate", "shoot", "check"):
        hero = world.hero["seat"]
        return tuple(n for n in living(world) if n != hero)
    return ()
