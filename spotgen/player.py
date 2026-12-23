"""Агент-игрок: варианты ответа за героя."""
from __future__ import annotations

from dataclasses import dataclass

from . import config, prompts, views
from .errors import Issue
from .guard import seal
from .knowledge import Knowledge, sandbox
from .leak_check import option_leaks
from .llm import LlmClient, LlmRequest
from .llm_schemas import player_schema
from .references import reading_issues, reading_schema
from .timeline import LIFT_LABELS, day_moment, legal_targets, vote_facts
from .world import World

SYSTEM = "Ты — игрок-агент и автор вариантов для тренажёра по спортивной мафии. Отвечай по схеме."


@dataclass(frozen=True)
class PlayerAnswer:
    analysis: str
    win_plan: str
    chosen: str
    options: tuple[dict, ...]  # {id, action, text, rationale}


def clean_action(action: dict) -> dict:
    if action["type"] == "free":
        return {"type": "free", "label": action.get("label") or ""}
    return {"type": action["type"], "target": action.get("target")}


def option_range(world: World) -> tuple[int, int]:
    """Два варианта — только когда выбирать больше не из чего: подъём или две цели."""
    two_targets = world.question["type"] != "free" and len(legal_targets(world)) == 2
    return (2, 2) if two_targets or day_moment(world) == "lift" else (3, 4)


def option_issues(data: dict, world: World) -> tuple[Issue, ...]:
    kind = world.question["type"]
    targets = legal_targets(world)
    issues, seen = [], set()
    ids = [o["id"] for o in data["options"]]
    if len(set(ids)) != len(ids):
        issues.append(Issue("PLAYER_OUTPUT", "Идентификаторы вариантов повторяются"))
    for o in data["options"]:
        action = clean_action(o["action"])
        if action["type"] != kind:
            issues.append(Issue("PLAYER_OUTPUT", f"Действие {action['type']} не подходит вопросу {kind}"))
        elif kind == "free":
            if not action["label"].strip():
                issues.append(Issue("PLAYER_OUTPUT", "У свободного действия нет label"))
        elif action["target"] not in targets:
            issues.append(Issue("PLAYER_OUTPUT", f"Цель {action['target']} вне допустимых {list(targets)}"))
        key = action.get("label", action.get("target"))
        if key in seen:
            issues.append(Issue("PLAYER_OUTPUT", f"Повтор действия {key}"))
        seen.add(key)
    least, most = option_range(world)
    if not least <= len(ids) <= most:
        issues.append(Issue("PLAYER_OUTPUT", f"Вариантов должно быть от {least} до {most}, получено {len(ids)}"))
    if day_moment(world) == "lift":
        labels = sorted(o["action"].get("label") or "" for o in data["options"])
        if labels != sorted(LIFT_LABELS):
            issues.append(Issue("PLAYER_OUTPUT", f"При подъёме нужны label: {', '.join(LIFT_LABELS)}"))
    if data["chosen"] not in ids:
        issues.append(Issue("PLAYER_OUTPUT", "chosen не совпадает ни с одним id"))
    issues += option_leaks([{"id": o["id"], "action": clean_action(o["action"]), "text": o["text"]} for o in data["options"]])
    return tuple(issues)


def run_player(
    world: World, projection: tuple[dict, ...], client: LlmClient, knowledge: Knowledge
) -> PlayerAnswer:
    role = world.hero["role"]
    payload = seal("player", {"view": views.hero_view(world), "projection": list(projection)}, world)
    own = knowledge.references_for(role)
    least, most = option_range(world)
    targets = ", ".join(map(str, legal_targets(world))) or "любые"
    if day_moment(world) == "lift":
        targets = "не нужны, решение — за или против подъёма"
    user = prompts.render(
        "player",
        common=prompts.common_block(knowledge.rules_core),
        norms=prompts.norms_block(),
        compass=knowledge.compass[role],
        references=prompts.references_block(knowledge.references_index(role), world.topic),
        question_type=world.question["type"],
        targets=targets,
        count="Ровно два" if most == 2 else f"{least}–{most}",
        moment=prompts.moment_block(vote_facts(world), "player"),
        view=prompts.data_block("view", seal("player", {"view": payload.data["view"]}, world)),
        projection=prompts.data_block("projection", seal("player", {"projection": payload.data["projection"]}, world)),
    )
    with sandbox(own) as cwd:
        request = LlmRequest(
            "player", config.MODEL_PLAYER, SYSTEM, user, reading_schema(player_schema(least, most), own), cwd,
            with_tools=True, knowledge_id=knowledge.id_for(role),
        )
        data = client.call(request, lambda d: reading_issues(d, own, world.topic) + option_issues(d, world)).data
    options = tuple(
        {"id": o["id"], "action": clean_action(o["action"]), "text": o["text"], "rationale": o["rationale"]}
        for o in data["options"]
    )
    return PlayerAnswer(data["analysis"], data["winPlan"], data["chosen"], options)
