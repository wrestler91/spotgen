"""Все бесплатные проверки ситуации до первого платного вызова."""
from __future__ import annotations

from dataclasses import dataclass

from .completeness import MissingItem, check_consistency, find_missing
from .day_votes import day_findings
from .errors import Issue
from .leak_check import input_leaks
from .timeline import day_moment, legal_targets
from .validate import probe_spot, project_issues
from .world import World

MIN_TARGETS = 2
TARGETED = ("vote", "nominate", "shoot", "check")
# тип вопроса -> (роли героя, период, стадии); None — без ограничения
SUPPORT = {
    "vote": (None, "day", ("speeches", "nomination", "vote")),
    "nominate": (None, "day", ("speeches", "nomination")),
    "check": (("sheriff", "don"), "night", ("night",)),
    "shoot": (("mafia", "don"), "night", ("night",)),
}


@dataclass(frozen=True)
class Preflight:
    missing: tuple[MissingItem, ...]
    errors: tuple[Issue, ...]
    warnings: tuple[Issue, ...]

    @property
    def ok(self) -> bool:
        return not self.missing and not self.errors


def _question_support(world: World) -> list[Issue]:
    kind = world.question["type"]
    period, stage = world.phase["period"], world.phase["stage"]
    role = world.hero["role"]
    bad = Issue("QUESTION_UNSUPPORTED", f"Вопрос {kind} не поддержан для роли {role} в фазе {period}/{stage}")
    if stage == "bestMove" or kind == "bestMove":
        return [Issue("QUESTION_UNSUPPORTED", "Вопрос bestMove в этой версии не поддерживается")]
    if day_moment(world) == "lift" and kind != "free":
        return [Issue("QUESTION_UNSUPPORTED", 'О подъёме возможен только вопрос type: "free"')]
    if kind == "free":
        allowed = period == "day" or role in ("sheriff", "mafia", "don")
        return [] if allowed else [bad]
    roles, need_period, stages = SUPPORT[kind]
    ok = (roles is None or role in roles) and period == need_period and stage in stages
    return [] if ok else [bad]


def _vote_issues(world: World) -> tuple[list[Issue], list[Issue]]:
    """Цепочка голосований каждого дня, где она записана: (ошибки, предупреждения)."""
    errors: list[Issue] = []
    warnings: list[Issue] = []
    phase = world.phase
    for day in sorted({e["day"] for e in world.public_log if e["type"] == "vote"}):
        final = not (phase["period"] == "day" and phase["number"] == day)
        for found in day_findings(world.public_log, day, final):
            target = warnings if found.code == "LIFT_UNKNOWN" else errors
            target.append(Issue(found.code, found.message))
    return errors, warnings


def _self_target(world: World) -> list[Issue]:
    targets = legal_targets(world)
    others = [n for n in targets if n != world.hero["seat"]]
    if world.question["type"] == "vote" and len(targets) >= MIN_TARGETS and len(others) < MIN_TARGETS:
        return [Issue(
            "SELF_TARGET", "Кроме самого героя, цель одна: выбор вырожден. Подойдёт вопрос типа free",
        )]
    return []


def preflight(world: World) -> Preflight:
    missing = find_missing(world)
    if missing:
        return Preflight(missing, (), ())
    errors: list[Issue] = list(check_consistency(world))
    support = _question_support(world)
    errors += support
    vote_errors, warnings = _vote_issues(world)
    errors += vote_errors
    if not support:
        warnings += _self_target(world)
    kind = world.question["type"]
    if not support and kind in TARGETED and len(legal_targets(world)) < MIN_TARGETS:
        errors.append(Issue(
            "TOO_FEW_TARGETS",
            f"Допустимых целей меньше {MIN_TARGETS}: выбирать не из чего. "
            'Задай question.type: "free" или смени ситуацию',
        ))
    leaks = input_leaks(world)
    errors += leaks.errors
    if not errors:
        found = project_issues(probe_spot(world))
        errors += found.own + found.foreign
    return Preflight((), tuple(errors), (*warnings, *leaks.warnings))
