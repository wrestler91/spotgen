"""Запечатанные данные для промптов: белый список ключей, запрет скрытых полей
и независимая сверка значений с первоисточником (World)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .errors import Issue, SpotgenError
from .projection import check_projection
from .timeline import vote_facts
from .world import World, hero_hidden_knowledge

FORBIDDEN_KEYS = frozenset({
    "trueRoles", "sheriffChecks", "donChecks", "agreement", "reasoning", "winPlan",
    "chosen", "rationale", "privateAction", "evaluation", "grade",
})
PUBLIC_KEYS = frozenset({"phase", "seats", "publicLog", "speechTags", "speakingOrder", "spokenToday", "voteMoment"})
ROLE_AUDIENCES = frozenset({"peaceful", "sheriff", "mafia", "don"})
# `agreement` запрещён рекурсивно везде, кроме этих двух аудиторий.
AGREEMENT_AUDIENCES = frozenset({"mafia", "don"})

AUDIENCE_KEYS: dict[str, frozenset[str]] = {
    "peaceful": PUBLIC_KEYS | {"tableFacts", "seatContext"},
    "sheriff": PUBLIC_KEYS | {"tableFacts", "ownSeats", "checks"},
    "mafia": PUBLIC_KEYS | {"tableFacts", "ownSeats", "partners", "agreement"},
    "don": PUBLIC_KEYS | {"tableFacts", "ownSeats", "partners", "checks", "agreement"},
    "player": frozenset({"view", "projection"}),
    "judge": frozenset({"view", "projection", "options"}),
}


@dataclass(frozen=True)
class SealedPayload:
    audience: str
    data: Any


def _leak(message: str) -> SpotgenError:
    return SpotgenError.of("GUARD_LEAK", message)


def _find_forbidden(node: Any, allowed: frozenset[str], path: str = "") -> str | None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in FORBIDDEN_KEYS and key not in allowed:
                return f"{path}/{key}"
            found = _find_forbidden(value, allowed, f"{path}/{key}")
            if found:
                return found
    elif isinstance(node, (list, tuple)):
        for i, value in enumerate(node):
            found = _find_forbidden(value, allowed, f"{path}/{i}")
            if found:
                return found
    return None


def _expected_checks(world: World, role: str) -> list[dict]:
    raw = world.sheriff_checks if role == "sheriff" else world.don_checks
    return [
        {"night": c["night"], "seat": c["seat"], "result": c["result"]}
        for c in raw or () if c["seat"] is not None
    ]


def _expected_partners(world: World, role: str) -> list[dict]:
    wanted = "don" if role == "mafia" else "mafia"
    return [{"seat": e["seat"], "role": wanted} for e in world.true_roles if e["role"] == wanted]


def _check_values(audience: str, payload: dict, world: World) -> None:
    if "checks" in payload and payload["checks"] != _expected_checks(world, audience):
        raise _leak(f"checks для {audience} не совпадают с данными мира")
    if "partners" in payload:
        got = sorted(payload["partners"], key=lambda p: (p["role"], p["seat"]))
        want = sorted(_expected_partners(world, audience), key=lambda p: (p["role"], p["seat"]))
        if got != want:
            raise _leak(f"partners для {audience} не совпадают с данными мира")
    if "agreement" in payload:
        want = [a for a in world.agreement or () if a["seat"] is not None]
        if payload["agreement"] != want:
            raise _leak(f"agreement для {audience} не совпадает с данными мира")
    if audience in ROLE_AUDIENCES and payload.get("voteMoment") != vote_facts(world):
        raise _leak(f"voteMoment для {audience} не совпадает с данными мира")
    view = payload.get("view")
    if view is not None and audience in ("player", "judge"):
        if view.get("hiddenKnowledge", {}) != hero_hidden_knowledge(world):
            raise _leak("hiddenKnowledge героя не совпадает с данными мира")
        if view.get("voteMoment") != vote_facts(world):
            raise _leak("voteMoment не совпадает с данными мира")
    projection = payload.get("projection")
    if projection is not None:
        issues = check_projection(list(projection), world)
        if issues:
            raise SpotgenError(*[Issue("GUARD_LEAK", i.message) for i in issues])


def seal(audience: str, payload: dict, world: World | None = None) -> SealedPayload:
    """`world` может отсутствовать только в `calibrate`, где мира нет."""
    allowed = AUDIENCE_KEYS.get(audience)
    if allowed is None:
        raise _leak(f"Неизвестная аудитория: {audience}")
    extra = sorted(set(payload) - allowed)
    if extra:
        raise _leak(f"Ключи вне белого списка {audience}: {extra}")
    permitted = frozenset({"agreement"}) if audience in AGREEMENT_AUDIENCES else frozenset()
    hit = _find_forbidden(payload, permitted)
    if hit:
        raise _leak(f"Запрещённое поле в данных для {audience}: {hit}")
    if world is not None:
        _check_values(audience, payload, world)
    return SealedPayload(audience, payload)
