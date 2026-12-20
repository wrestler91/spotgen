"""Сравнение судьи с авторскими оценками существующих спотов."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from . import config
from .errors import SpotgenError
from .judge import aggregate, run_judges
from .knowledge import Knowledge
from .llm import LlmClient

HERO_VIEW_KEYS = (
    "phase", "seats", "publicLog", "speechTags", "hero", "hiddenKnowledge",
    "criticalRound", "question",
)
SEVERE_PAIRS = (("best", ("err", "blunder")), ("blunder", ("best",)))


@dataclass(frozen=True)
class SpotResult:
    spot_id: str
    rows: tuple[tuple[str, str, str], ...]  # (key, авторская, судья)
    best_match: bool
    severe: int
    disagreement: bool
    stop: str  # код остановки агрегации или ""


def find_spot(spot_id: str) -> dict:
    matches = list(config.SPOTS_DIR.glob(f"*/*/{spot_id}.json"))
    if len(matches) != 1:
        raise SpotgenError.of("SPOT_NOT_FOUND", f"Спот не найден или неоднозначен: {spot_id}")
    return json.loads(matches[0].read_text(encoding="utf-8"))


def spot_hero_view(spot: dict) -> dict:
    return {k: spot[k] for k in HERO_VIEW_KEYS if k in spot}


def _seed(spot_id: str) -> str:
    return hashlib.sha256(spot_id.encode()).hexdigest()[:12]


def calibrate_spot(
    spot_id: str, client: LlmClient, knowledge: Knowledge, samples: int
) -> SpotResult:
    spot = find_spot(spot_id)
    authored = {e["key"]: e["grade"] for e in spot["evaluation"]}
    options = [
        {"id": o["key"], "action": o["action"], "text": o["text"]} for o in spot["options"]
    ]
    answers = run_judges(
        spot_hero_view(spot), None, options, client, knowledge, samples,
        _seed(spot_id), label=f"{spot_id}-judge",
    )
    ids = [o["id"] for o in options]
    try:
        verdict = aggregate(answers, ids)
    except SpotgenError as err:
        code = err.issues[0].code
        rows = tuple((k, authored[k], "—") for k in ids)
        return SpotResult(spot_id, rows, False, 0, True, code)
    judged = {k: g for k, g, _ in verdict.grades}
    rows = tuple((k, authored[k], judged[k]) for k in ids)
    authored_best = {k for k, g in authored.items() if g == "best"}
    judged_best = {k for k, g in judged.items() if g == "best"}
    severe = sum(
        1 for k in ids for a, bad in SEVERE_PAIRS if authored[k] == a and judged[k] in bad
    )
    return SpotResult(
        spot_id, rows, bool(authored_best & judged_best), severe, verdict.disagreement, ""
    )


def summarize(results: tuple[SpotResult, ...]) -> str:
    lines = []
    for r in results:
        lines.append(f"{r.spot_id}" + (f"  [СТОП: {r.stop}]" if r.stop else ""))
        for key, authored, judged in r.rows:
            mark = "" if authored == judged else "  <- расхождение"
            lines.append(f"  {key}: авторская {authored:<7} судья {judged:<7}{mark}")
    total = len(results)
    matches = sum(r.best_match for r in results)
    severe = sum(r.severe for r in results)
    disagreements = sum(r.disagreement for r in results)
    lines.append("")
    lines.append(f"Лучший вариант совпал: {matches} из {total}")
    lines.append(f"Грубых расхождений: {severe}")
    lines.append(f"Запусков с disagreement: {disagreements} из {total}")
    return "\n".join(lines)


def run_calibration(
    spot_ids: list[str], client: LlmClient, knowledge: Knowledge, samples: int, out: Path
) -> tuple[SpotResult, ...]:
    results = tuple(calibrate_spot(s, client, knowledge, samples) for s in spot_ids)
    out.write_text(summarize(results) + "\n", encoding="utf-8")
    return results
