"""Поиск недостающих и противоречивых данных ситуации."""
from __future__ import annotations

import json
from dataclasses import dataclass

from . import config
from .errors import Issue
from .world import World, role_at, seats_of


@dataclass(frozen=True)
class MissingItem:
    path: str
    message: str
    example: str


def _topics_for(role: str) -> list[str]:
    topics = json.loads(config.TOPICS_FILE.read_text(encoding="utf-8"))["topics"]
    return [t["slug"] for t in topics if t["role"] == role]


def _death(world: World, seat: int) -> tuple[str, int] | None:
    """('night', n) — убит ночью n; ('day', n) — выведен днём n."""
    for e in world.public_log:
        if e["type"] == "killed" and e["seat"] == seat:
            return ("night", e["night"])
        if e["type"] == "eliminated" and e["seat"] == seat:
            return ("day", e["day"])
    return None


def _required_nights(world: World, holder: int) -> list[int]:
    last = world.phase["number"] - 1
    death = _death(world, holder)
    nights = []
    for n in range(1, last + 1):
        if death and ((death[0] == "day" and death[1] <= n) or (death[0] == "night" and death[1] <= n)):
            continue  # в ночь собственной гибели запись необязательна
        nights.append(n)
    return nights


def _until_sheriff_found(world: World, checks: tuple | None, nights: list[int]) -> list[int]:
    """Дону, нашедшему шерифа, дальше проверять некого."""
    sheriffs = seats_of(world, "sheriff")
    found = [c["night"] for c in checks or () if c["seat"] in sheriffs]
    return [n for n in nights if not found or n <= min(found)]


def _missing_checks(world: World, role: str, key: str, checks: tuple | None) -> list[MissingItem]:
    holders = seats_of(world, role)
    if not holders:
        return []
    nights = _required_nights(world, holders[0])
    if role == "don":
        nights = _until_sheriff_found(world, checks, nights)
    have = {c["night"] for c in checks or ()}
    absent = [n for n in nights if n not in have]
    if not absent:
        return []
    word = "шерифа" if role == "sheriff" else "дона"
    example = "1:7 red" if role == "sheriff" else "1:7 notSheriff"
    return [MissingItem(
        f"world.{key}",
        f"Нет проверок {word} за ночи {absent}. Если проверки не было, укажи seat: null (ответ «2:-»)",
        example,
    )]


def _missing_nominations(world: World) -> list[MissingItem]:
    items = []
    for vote in (e for e in world.public_log if e["type"] == "vote"):
        day = vote["day"]
        nominated = {e["target"] for e in world.public_log if e["type"] == "nomination" and e["day"] == day}
        need = {b["target"] for b in vote["ballots"]} - nominated
        if not need:
            continue
        hint = f"не выставлены цели бюллетеней: {sorted(need)}. "
        items.append(MissingItem(
            f"situation.nominations.{day}",
            f"День {day}: {hint}Кто кого выставил (формат «кто>кого»)?",
            "8>7, 5>3, 2>5, 3>6, 9>2, 10>4",
        ))
    return items


def find_missing(world: World) -> tuple[MissingItem, ...]:
    items: list[MissingItem] = []
    role = world.hero["role"]
    topics = _topics_for(role)
    if world.topic is None or world.topic not in topics:
        items.append(MissingItem("topic", f"Тема не указана или неизвестна. Допустимые: {', '.join(topics)}", topics[0]))
    if world.question is None:
        items.append(MissingItem(
            "situation.question", "Нет вопроса спота (type, text, hint)",
            '{"type": "vote", "text": "В кого голосуете?", "hint": "…"}',
        ))
    on_day_one = world.phase["period"] == "day" and world.phase["number"] == 1
    has_split = any(e["type"] == "split" for e in world.public_log)
    if not has_split and not on_day_one:
        items.append(MissingItem(
            "situation.publicLog", "Нет события split дня 1: кто с кем попился и кто решил (1 или 10)",
            "1 5 10",
        ))
    for need, label, count in (("sheriff", "шериф", 1), ("don", "дон", 1), ("mafia", "мафия", 2)):
        have = sum(1 for e in world.true_roles if e["role"] == need)
        if have < count:
            items.append(MissingItem("world.trueRoles", f"Не указан(а) {label}: нужно мест {count}, указано {have}", f"3 {need}"))
    items += _missing_nominations(world)
    items += _missing_checks(world, "sheriff", "sheriffChecks", world.sheriff_checks)
    items += _missing_checks(world, "don", "donChecks", world.don_checks)
    if (world.question or {}).get("type") == "shoot" and world.phase["period"] == "night":
        night = world.phase["number"]
        if not any(a["night"] == night for a in world.agreement or ()):
            items.append(MissingItem(
                "world.agreement", f"Нет договорённого отстрела на ночь {night} (seat: null — нет договорённости)",
                f"{night}:6",
            ))
    return tuple(items)


def _check_roles(world: World) -> list[Issue]:
    issues: list[Issue] = []
    hero = world.hero
    at_hero = next((e["role"] for e in world.true_roles if e["seat"] == hero["seat"]), None)
    if hero["role"] == "peaceful" and at_hero is not None:
        issues.append(Issue("WORLD_INCONSISTENT", f"Герой мирный, но trueRoles называет место {hero['seat']} как {at_hero}"))
    if hero["role"] != "peaceful" and world.true_roles and at_hero != hero["role"]:
        issues.append(Issue("WORLD_INCONSISTENT", f"trueRoles не называет героя ({hero['role']}) на месте {hero['seat']}"))
    seats = [e["seat"] for e in world.true_roles]
    if len(set(seats)) != len(seats):
        issues.append(Issue("WORLD_INCONSISTENT", "В trueRoles повторяется место"))
    counts = {r: sum(1 for e in world.true_roles if e["role"] == r) for r in ("mafia", "don", "sheriff")}
    if counts["mafia"] > 2 or counts["don"] > 1 or counts["sheriff"] > 1:
        issues.append(Issue("WORLD_INCONSISTENT", f"Состав trueRoles не по правилам: {counts}"))
    return issues


def _check_list(world: World, role: str, checks: tuple | None) -> list[Issue]:
    issues: list[Issue] = []
    holders = seats_of(world, role)
    seen: set[int] = set()
    last = world.phase["number"] - 1
    killed_n1 = next((e["seat"] for e in world.public_log if e["type"] == "killed" and e["night"] == 1), None)
    for c in checks or ():
        seat = c["seat"]
        if seat is None:
            continue
        label = f"{role}: ночь {c['night']}, место {seat}"
        if holders and seat == holders[0]:
            issues.append(Issue("WORLD_INCONSISTENT", f"{label} — проверка самого себя"))
        if seat in seen:
            issues.append(Issue("WORLD_INCONSISTENT", f"{label} — место проверено повторно"))
        seen.add(seat)
        if c["night"] > last:
            issues.append(Issue("WORLD_INCONSISTENT", f"{label} — проверка ночи, которой ещё не было"))
        if role == "don" and c["night"] == 1 and seat == killed_n1:
            issues.append(Issue("WORLD_INCONSISTENT", f"{label} — дон не проверяет убитого в ночь 1 (правило 4.6.9)"))
        actual = role_at(world, seat)
        black = actual in ("mafia", "don")
        wrong = {
            "red": black, "black": not black,
            "sheriff": actual != "sheriff", "notSheriff": actual == "sheriff",
        }[c["result"]]
        if wrong and world.true_roles:
            issues.append(Issue("WORLD_INCONSISTENT", f"{label}: результат {c['result']} противоречит trueRoles"))
    return issues


def _first_night(world: World) -> list[Issue]:
    miss = any(e["type"] == "miss" and e["night"] == 1 for e in world.public_log)
    number = world.phase["number"]
    later = number >= 2
    killed = any(e["type"] == "killed" and e["night"] == 1 for e in world.public_log)
    if miss or (later and not killed):
        return [Issue("FIRST_NIGHT_MISS", "Промах в ночь 1 не используется: в логе нужен killed ночи 1")]
    return []


def check_consistency(world: World) -> tuple[Issue, ...]:
    return tuple(
        _check_roles(world)
        + _check_list(world, "sheriff", world.sheriff_checks)
        + _check_list(world, "don", world.don_checks)
        + _first_night(world)
    )
