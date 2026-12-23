"""Что уходит на страницу: сводка ответа агентов и вопросы диалога отзыва."""
from __future__ import annotations

from ..feedback import action_name
from ..feedback_flow import Ask, Finished
from ..pipeline import Analysis
from ..runlog import RunLog

EXPLANATION_KEYS = ("principle", "calculation", "typicalMistake")


def analysis_summary(result: Analysis, run: RunLog) -> dict:
    """Только то, что видит автор в CLI: решения ролей и проекция сюда не входят."""
    verdict = result.verdict
    grades = {k: (g, c) for k, g, c in verdict.grades}
    return {
        "options": [
            {
                "id": o["id"], "action": action_name(o["action"]), "text": o["text"],
                "grade": grades[o["id"]][0], "comment": grades[o["id"]][1],
                "chosen": o["id"] == result.player.chosen,
            }
            for o in result.options
        ],
        "explanation": {k: verdict.explanation[k] for k in EXPLANATION_KEYS if verdict.explanation.get(k)},
        "difficulty": verdict.difficulty,
        "disagreement": verdict.disagreement,
        "reasons": list(verdict.reasons),
        "callCount": len(result.client.stats),
        "runDir": str(run.path),
    }


def ask_payload(ask: Ask) -> dict:
    return {"key": ask.key, "kind": ask.kind, "required": ask.required, "detail": ask.detail, "preview": ask.preview}


def finished_payload(done: Finished) -> dict:
    return {"outcome": done.outcome, "path": str(done.path) if done.path else None}
