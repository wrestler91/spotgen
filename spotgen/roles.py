"""Агенты ролей: решения по местам в рамках горизонта проекции."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from . import config, prompts, views
from .errors import Issue
from .guard import seal
from .knowledge import Knowledge, sandbox
from .llm import LlmClient, LlmRequest
from .llm_schemas import role_schema
from .projection import allowed_fields, entry_issues
from .references import reading_issues, reading_schema
from .timeline import day_moment, living, vote_facts
from .world import World, role_at

SYSTEM = "Ты — игрок-агент в спортивной мафии. Отвечай строго по схеме."


@dataclass(frozen=True)
class RoleDecision:
    role: str
    per_seat: tuple[dict, ...]
    win_plan: str


def roles_to_run(world: World) -> tuple[str, ...]:
    hero = world.hero["role"]
    roles = config.ROLES if hero == "peaceful" else tuple(r for r in config.ROLES if r != hero)
    return tuple(r for r in roles if requested_seats(world, r))


def requested_seats(world: World, role: str) -> tuple[int, ...]:
    alive = living(world)
    if role == "peaceful":
        return alive  # агент не знает, кто мирный: код отфильтрует
    return tuple(s for s in alive if role_at(world, s) == role and s != world.hero["seat"])


def _dedupe(entries: list[dict]) -> list[dict]:
    """Модель иногда повторяет место: оставляем первую запись."""
    seen: set[int] = set()
    out = []
    for e in entries:
        if e["seat"] not in seen:
            seen.add(e["seat"])
            out.append(e)
    return out


def _check(world: World, role: str):
    wanted = sorted(requested_seats(world, role))

    def check(data: dict) -> tuple[Issue, ...]:
        entries = _dedupe(data["perSeat"])
        seats = sorted(e["seat"] for e in entries)
        issues = []
        if seats != wanted:
            issues.append(Issue("ROLE_OUTPUT", f"Нужны решения ровно по местам {wanted}, получено {seats}"))
            return tuple(issues)
        for e in entries:
            behavior = {k: v for k, v in e["publicBehavior"].items() if v is not None and v != []}
            issues += entry_issues({"seat": e["seat"], **behavior}, world)
        return tuple(issues)
    return check


def _horizon_text(world: World, seats: tuple[int, ...]) -> str:
    return "; ".join(
        f"место {s}: {', '.join(sorted(allowed_fields(world, s))) or 'ничего'}" for s in seats
    )


def _run_one(world: World, role: str, client: LlmClient, knowledge: Knowledge) -> RoleDecision:
    seats = requested_seats(world, role)
    view = seal(role, views.role_view(world, role), world)
    own = knowledge.references_for(role)
    user = prompts.render(
        f"role_{role}",
        common=prompts.common_block(knowledge.rules_core),
        norms=prompts.norms_block(),
        compass=knowledge.compass[role],
        references=prompts.references_block(knowledge.references_index(role), world.topic),
        seats=", ".join(map(str, seats)),
        horizon=_horizon_text(world, seats),
        moment=prompts.moment_block(vote_facts(world), "role"),
        view=prompts.data_block("view", view),
    )
    check = _check(world, role)
    with sandbox(own) as cwd:
        request = LlmRequest(
            f"role-{role}", config.MODEL_ROLE, SYSTEM, user, reading_schema(role_schema(lift=day_moment(world) == "lift"), own), cwd,
            with_tools=True, knowledge_id=knowledge.id_for(role),
        )
        data = client.call(request, lambda d: reading_issues(d, own, world.topic) + check(d)).data
    per_seat = []
    for e in _dedupe(data["perSeat"]):
        if role == "peaceful" and (role_at(world, e["seat"]) != "peaceful" or e["seat"] == world.hero["seat"]):
            continue
        behavior = {k: v for k, v in e["publicBehavior"].items() if v is not None and v != []}
        per_seat.append({**e, "publicBehavior": behavior})
    return RoleDecision(role, tuple(per_seat), data["winPlan"])


def run_roles(world: World, client: LlmClient, knowledge: Knowledge) -> dict[str, RoleDecision]:
    roles = roles_to_run(world)
    with ThreadPoolExecutor(max_workers=config.MAX_PARALLEL) as pool:
        futures = {r: pool.submit(_run_one, world, r, client, knowledge) for r in roles}
        return {r: f.result() for r, f in futures.items()}
