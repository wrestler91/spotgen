"""Судья: независимые выборки оценок и детерминированная агрегация."""
from __future__ import annotations

import random
import re
import statistics
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Mapping, Sequence

from . import config, knowledge as kn, prompts
from .errors import Issue, SpotgenError
from .guard import seal
from .llm import LlmClient, LlmRequest
from .llm_schemas import JUDGE_SCHEMA
from .references import reading_issues, reading_schema

SYSTEM = "Ты — судья-эксперт по спортивной мафии. Отвечай строго по заданной схеме."
VALID_SAMPLES = (1, 3, 5)
LETTER_REF = re.compile(r"(?i:вариант\w*)\s+[A-EА-Е1-5]\b")
NEUTRAL_ID = re.compile(r"\bv[1-5]\b")


@dataclass(frozen=True)
class JudgeAnswer:
    sample: int
    grades: Mapping[str, tuple[str, str]]  # id -> (grade, comment)
    explanation: Mapping[str, str]
    difficulty: int


@dataclass(frozen=True)
class Verdict:
    grades: tuple[tuple[str, str, str], ...]  # (id, grade, comment) в порядке options
    explanation: Mapping[str, str]
    difficulty: int
    promoted: bool
    disagreement: bool
    reasons: tuple[str, ...]


def _neutral_ids(option_ids: Sequence[str], seed: str, sample: int) -> dict[str, str]:
    order = list(option_ids)
    random.Random(f"{seed}:{sample}").shuffle(order)
    return {real: f"v{i + 1}" for i, real in enumerate(order)}


def _check_answer(expected: set[str]):
    def check(data: dict) -> tuple[Issue, ...]:
        ids = [g["id"] for g in data["grades"]]
        issues = []
        if sorted(ids) != sorted(expected):
            issues.append(Issue(
                "JUDGE_GRADES", f"Оценить нужно ровно варианты {sorted(expected)}, получено {sorted(ids)}"
            ))
        for g in data["grades"]:
            if LETTER_REF.search(g["comment"]) or NEUTRAL_ID.search(g["comment"]):
                issues.append(Issue("JUDGE_COMMENT", f"Комментарий ссылается на вариант: «{g['comment']}»"))
        return tuple(issues)
    return check


def _one_sample(sample, seed, label, view, projection, options, client, knowledge, world=None):
    option_ids = [o["id"] for o in options]
    neutral = _neutral_ids(option_ids, seed, sample)
    presented = sorted(options, key=lambda o: neutral[o["id"]])
    payload = seal("judge", world=world, payload={
        "view": view,
        "projection": projection,
        "options": [
            {"id": neutral[o["id"]], "action": o["action"], "text": o["text"]} for o in presented
        ],
    })
    # Калибровка (world is None) сравнивает судью с автором, поэтому идёт без эталонов.
    role = world.hero["role"] if world is not None else None
    own = knowledge.references_for(role) if role else ()
    user = prompts.render(
        "judge",
        references=prompts.references_block(knowledge.references_index(role), world.topic) if own else "",
        common=prompts.common_block(knowledge.rules_core),
        norms=prompts.norms_block(),
        view=prompts.data_block("view", seal("judge", {"view": payload.data["view"]}, world)),
        projection=(
            "Прогноза поведения стола нет."
            if projection is None
            else prompts.data_block("projection", seal("judge", {"projection": projection}, world))
        ),
        options=prompts.data_block("options", seal("judge", {"options": payload.data["options"]}, world)),
    )
    with kn.sandbox(own, with_book=False) as cwd:
        request = LlmRequest(
            f"{label}-{sample}", config.MODEL_JUDGE, SYSTEM, user, reading_schema(JUDGE_SCHEMA, own), cwd,
            with_tools=bool(own), knowledge_id=knowledge.id_for(role) if own else "",
        )
        check = _check_answer(set(neutral.values()))
        result = client.call(
            request, lambda d: (reading_issues(d, own, world.topic) if own else ()) + check(d)
        )
    back = {v: k for k, v in neutral.items()}
    data = result.data
    return JudgeAnswer(
        sample=sample,
        grades={back[g["id"]]: (g["grade"], g["comment"]) for g in data["grades"]},
        explanation=dict(data["explanation"]),
        difficulty=data["difficulty"],
    )


def run_judges(
    hero_view: dict,
    projection: Sequence[dict] | None,
    options: Sequence[dict],
    client: LlmClient,
    knowledge: kn.Knowledge,
    samples: int,
    seed: str,
    label: str = "judge",
    world=None,
) -> tuple[JudgeAnswer, ...]:
    if samples not in VALID_SAMPLES:
        raise SpotgenError.of("JUDGE_SAMPLES", f"Число выборок судьи должно быть 1, 3 или 5, а не {samples}")
    with ThreadPoolExecutor(max_workers=config.MAX_PARALLEL) as pool:
        futures = [
            pool.submit(_one_sample, s, seed, label, hero_view, projection, options, client, knowledge, world)
            for s in range(1, samples + 1)
        ]
        return tuple(f.result() for f in futures)


def _rank(grade: str) -> int:
    return config.GRADES.index(grade)


def aggregate(samples: Sequence[JudgeAnswer], option_ids: Sequence[str]) -> Verdict:
    if len(samples) % 2 == 0:
        raise SpotgenError.of("JUDGE_SAMPLES", "Число выборок должно быть нечётным")
    ranks = {o: [_rank(s.grades[o][0]) for s in samples] for o in option_ids}
    median = {o: int(statistics.median(r)) for o, r in ranks.items()}
    promoted = False
    if 0 not in median.values():
        oks = [o for o in option_ids if median[o] == 1]
        if not oks:
            raise SpotgenError.of(
                "NO_BEST_OPTION", "Ни один вариант не оценён выше «неточности»; повтори с шага игрока"
            )
        winner = min(oks, key=lambda o: (sum(ranks[o]), option_ids.index(o)))
        median = {**median, winner: 0}
        promoted = True
    if len(set(median.values())) == 1:
        raise SpotgenError.of("FLAT_GRADES", "Все варианты получили одинаковую оценку: спот ничему не учит")

    def distance(s: JudgeAnswer) -> int:
        return sum(abs(_rank(s.grades[o][0]) - median[o]) for o in option_ids)

    base = min(samples, key=lambda s: (distance(s), s.sample))
    rows, sources = [], set()
    for o in option_ids:
        grade = config.GRADES[median[o]]
        matching = [s for s in samples if s.grades[o][0] == grade]
        if _rank(base.grades[o][0]) == median[o] or not matching:
            source = base
        else:
            source = matching[0]
        sources.add(source.sample)
        rows.append((o, grade, source.grades[o][1]))

    reasons = []
    if any(max(r) - min(r) >= 2 for r in ranks.values()):
        reasons.append("оценки одного варианта расходятся на две ступени и больше")
    if len({frozenset(o for o in option_ids if s.grades[o][0] == "best") for s in samples}) > 1:
        reasons.append("выборки называют разные лучшие варианты")
    if len(sources) > 1:
        reasons.append("комментарии взяты из разных выборок")
    if promoted:
        reasons.append("лучший вариант назначен повышением из «приемлемых»")
    return Verdict(
        grades=tuple(rows),
        explanation=dict(base.explanation),
        difficulty=base.difficulty,
        promoted=promoted,
        disagreement=bool(reasons),
        reasons=tuple(reasons),
    )
