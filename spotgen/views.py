"""Представления ситуации для ролей: что знает каждая роль."""
from __future__ import annotations

from .timeline import leaders, living, speaking_order, spoken_today, vote_facts
from .world import World, hero_hidden_knowledge, seats_of

PEACEFUL_TAGS = ("defends", "check_red", "red_sure", "red_lean")
ATTACK_TAGS = ("accuses", "check_black", "suspects", "not_red", "distrusts_sheriff", "vote_intent")


def _moment(world: World) -> dict:
    """Ключ есть только на переголосовании и подъёме: отпечатки прочих ситуаций не меняются."""
    facts = vote_facts(world)
    return {"voteMoment": facts} if facts else {}


def public_view(world: World) -> dict:
    return {
        "phase": world.phase,
        "seats": list(world.seats),
        "publicLog": list(world.public_log),
        "speechTags": list(world.speech_tags),
        "speakingOrder": list(speaking_order(world)),
        "spokenToday": sorted(spoken_today(world)),
        **_moment(world),
    }


def _tag_sources(world: World, tags: tuple[str, ...], seat: int) -> list[dict]:
    return [
        {"by": t["speaker"], "day": t["day"], "tag": t["tag"]}
        for t in world.speech_tags if t["tag"] in tags and seat in t.get("args", [])
    ]


def seat_context(world: World) -> dict[str, dict]:
    """Контекст каждого живого места только из публичных данных."""
    order = speaking_order(world)
    split = next((e for e in world.public_log if e["type"] == "split"), None)
    out = {}
    for seat in living(world):
        noms = [
            {"by": e["by"], "day": e["day"]}
            for e in world.public_log if e["type"] == "nomination" and e["target"] == seat
        ]
        votes = [
            {"by": v, "day": e["day"]}
            for e in world.public_log if e["type"] == "vote"
            for b in e["ballots"] if b["target"] == seat for v in b["voters"]
        ]
        ctx = {
            "position": order.index(seat) + 1 if seat in order else None,
            "calledPeacefulBy": _tag_sources(world, PEACEFUL_TAGS, seat),
            "attackedBy": _tag_sources(world, ATTACK_TAGS, seat),
            "nominatedBy": noms,
            "votedAgainstBy": votes,
        }
        lifts = [
            {"day": e["day"], "by": list(e["liftVoters"])}
            for e in world.public_log
            if e["type"] == "vote" and "liftVoters" in e and seat in leaders(e["ballots"])
        ]
        if lifts:
            ctx["liftVotes"] = lifts
        if split and seat in split["seats"]:
            partner = next(s for s in split["seats"] if s != seat)
            ctx["firstDaySplit"] = {"partner": partner, "decidedBy": split["decidedBy"]}
            if split.get("liftVoters"):
                ctx["firstDaySplit"]["liftVoters"] = list(split["liftVoters"])
        out[str(seat)] = ctx
    return out


def _partners(world: World, role: str) -> list[dict]:
    if role == "mafia":
        return [{"seat": s, "role": "don"} for s in seats_of(world, "don")]
    return [{"seat": s, "role": "mafia"} for s in seats_of(world, "mafia")]


def _checks(world: World, role: str) -> list[dict]:
    source = world.sheriff_checks if role == "sheriff" else world.don_checks
    return [
        {"night": c["night"], "seat": c["seat"], "result": c["result"]}
        for c in source or () if c["seat"] is not None
    ]


def role_view(world: World, role: str) -> dict:
    view = {**public_view(world), "tableFacts": list(world.table_facts)}
    if role == "peaceful":
        return {**view, "seatContext": seat_context(world)}
    view["ownSeats"] = list(seats_of(world, role))
    if role == "sheriff":
        return {**view, "checks": _checks(world, role)}
    view["partners"] = _partners(world, role)
    view["agreement"] = [a for a in world.agreement or () if a["seat"] is not None]
    if role == "don":
        view["checks"] = _checks(world, role)
    return view


def hero_view(world: World) -> dict:
    return {
        "phase": world.phase,
        "seats": list(world.seats),
        "hero": world.hero,
        "publicLog": list(world.public_log),
        "speechTags": list(world.speech_tags),
        "hiddenKnowledge": hero_hidden_knowledge(world),
        **({"criticalRound": world.critical_round} if world.critical_round is not None else {}),
        "question": world.question,
        **_moment(world),
    }

