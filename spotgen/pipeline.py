"""Оркестрация: preflight -> роли -> проекция."""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import projection
from .errors import SpotgenError
from .knowledge import Knowledge, load_knowledge
from .llm import LlmClient, Observer
from .preflight import preflight
from .judge import Verdict
from .player import PlayerAnswer
from .roles import RoleDecision, roles_to_run, run_roles
from .runlog import RunLog
from .selftest import ensure_selftest
from .views import hero_view, role_view
from .world import World
from . import config


@dataclass(frozen=True)
class Forecast:
    world: World
    knowledge: Knowledge
    decisions: dict[str, RoleDecision]
    projection: tuple[dict, ...]


Stage = Callable[[str, str], None]  # (ключ этапа, текст)


def _log(key: str, text: str) -> None:
    print(text, file=sys.stderr)


def planned_calls(world: World, text_input: bool = False) -> int:
    return len(roles_to_run(world)) + (1 if text_input else 0)


def planned_total(world: World, text_input: bool = False, judge_samples: int = config.JUDGE_SAMPLES) -> int:
    return planned_calls(world, text_input) + 1 + judge_samples


def forecast(
    world: World, run: RunLog, extra_calls: int = 0, client: LlmClient | None = None,
    on_stage: Stage = _log,
) -> Forecast:
    pre = preflight(world)
    if not pre.ok:
        raise SpotgenError(*pre.errors)
    knowledge = load_knowledge()
    ensure_selftest(LlmClient(40))
    client = client or LlmClient(LlmClient.call_budget(planned_calls(world) + extra_calls), run)
    run.write("world.json", world.raw)
    run.write("views.json", {
        "roles": {r: role_view(world, r) for r in roles_to_run(world)},
        "hero": hero_view(world),
    })
    on_stage("roles", "роли: запуск агентов")
    decisions = run_roles(world, client, knowledge)
    run.write("roles.json", {
        r: {"perSeat": list(d.per_seat), "winPlan": d.win_plan} for r, d in decisions.items()
    })
    proj = projection.project(
        {r: [{"seat": e["seat"], **e["publicBehavior"]} for e in d.per_seat] for r, d in decisions.items()},
        world,
    )
    run.write("projection.json", list(proj))
    run.write("report.json", {"models": {"role": config.MODEL_ROLE}, "calls": client.stats})
    on_stage("projection", f"проекция: {len(proj)} мест")
    return Forecast(world, knowledge, decisions, proj)


@dataclass(frozen=True)
class Analysis:
    forecast: Forecast
    player: PlayerAnswer
    verdict: Verdict
    options: tuple[dict, ...]
    client: LlmClient


def _judge_seed(world: World) -> str:
    import hashlib
    import json

    return hashlib.sha256(json.dumps(world.raw, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


def analyze(
    world: World, run: RunLog, judge_samples: int = config.JUDGE_SAMPLES,
    from_step: str | None = None, text_input: bool = False,
    observer: Observer | None = None, on_stage: Stage = _log,
) -> Analysis:
    from .judge import aggregate, run_judges
    from .player import run_player
    from .views import hero_view

    labels = tuple(f"judge-{i}" for i in range(1, 6))
    if from_step in ("player", "judge"):
        run.discard_from((("player",) if from_step == "player" else ()) + labels)
    budget = LlmClient.call_budget(planned_total(world, text_input, judge_samples))
    client = LlmClient(budget, run, observer)
    fc = forecast(world, run, client=client, on_stage=on_stage)
    on_stage("player", "игрок: запуск")
    player = run_player(world, fc.projection, client, fc.knowledge)
    run.write("player.json", {
        "analysis": player.analysis, "winPlan": player.win_plan,
        "chosen": player.chosen, "options": list(player.options),
    })
    judge_options = [{"id": o["id"], "action": o["action"], "text": o["text"]} for o in player.options]
    on_stage("judge", f"судья: {judge_samples} выборок")
    answers = run_judges(
        hero_view(world), list(fc.projection), judge_options, client, fc.knowledge,
        judge_samples, _judge_seed(world), world=world,
    )
    run.write("judges.json", [
        {"sample": a.sample, "grades": {k: list(v) for k, v in a.grades.items()},
         "explanation": dict(a.explanation), "difficulty": a.difficulty} for a in answers
    ])
    try:
        verdict = aggregate(answers, [o["id"] for o in judge_options])
    except SpotgenError as err:
        code = err.issues[0].code
        raise SpotgenError.of(
            code, f"{err.issues[0].message}. Повтори игрока: analyze … --resume {run.path} --from player"
        )
    chosen_grade = next((g for k, g, _ in verdict.grades if k == player.chosen), None)
    reasons = list(verdict.reasons)
    disagreement = verdict.disagreement
    if chosen_grade != "best":
        disagreement = True
        reasons.append("выбор игрока не совпал с лучшим вариантом судьи")
    verdict = type(verdict)(
        verdict.grades, verdict.explanation, verdict.difficulty, verdict.promoted,
        disagreement, tuple(reasons),
    )
    run.write("verdict.json", {
        "grades": [list(g) for g in verdict.grades], "explanation": dict(verdict.explanation),
        "difficulty": verdict.difficulty, "promoted": verdict.promoted,
        "disagreement": verdict.disagreement, "reasons": list(verdict.reasons),
    })
    run.write("report.json", {"calls": client.stats, "callCount": len(client.stats)})
    return Analysis(fc, player, verdict, tuple(player.options), client)


@dataclass(frozen=True)
class GenerateResult:
    path: Path
    analysis: Analysis


def generate(
    world: World, run: RunLog, judge_samples: int = config.JUDGE_SAMPLES,
    from_step: str | None = None, text_input: bool = False,
) -> GenerateResult:
    from .assemble import build_spot, next_id, write_spot
    from .errors import Issue
    from .leak_check import option_leaks
    from .validate import project_issues

    analysis = analyze(world, run, judge_samples, from_step, text_input)
    spot_id = next_id(world.hero["role"], world.topic)
    spot = build_spot(world, [dict(o) for o in analysis.options], analysis.verdict, spot_id)
    issues = list(option_leaks(spot["options"]))
    found = project_issues(spot)
    issues += list(found.own) + list(found.foreign)
    if issues:
        run.write("rejected.json", spot)
        raise SpotgenError(*issues)
    path = write_spot(spot, run.path)
    return GenerateResult(path, analysis)
