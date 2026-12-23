"""Отзыв автора на результат запуска -> эталон. Промпт агента: prompts/feedback.md."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Callable

try:
    import readline  # noqa: F401  без него терминал обрезает вставленные строки на 4096 байтах
except ImportError:
    pass

from . import config, prompts, references
from .errors import Issue, SpotgenError
from .guard import seal
from .knowledge import Knowledge, empty_dir
from .llm import LlmClient, LlmRequest
from .llm_schemas import FEEDBACK_SCHEMA, REFERENCE_GRADES
from .runlog import RunLog
from .timeline import legal_targets, living
from .views import hero_view
from .world import World, parse_world

Ask = Callable[[str], str]
SYSTEM = "Ты превращаешь отзыв автора в эталон для агентов по спортивной мафии. Отвечай по схеме."
TOP_SCORE = 5
MAX_ROUNDS = 8
DRAFT_FILE = "feedback.json"
GRADE_NAMES = {**dict(zip(config.GRADES, REFERENCE_GRADES)), "err": "ошибка", "blunder": "грубая ошибка"}
EXTRA_EXPLANATION = (("calculation", "Расчёт"), ("typicalMistake", "Типичная ошибка"))
CANCEL = "отмена"
YES, NO = ("y", "д", "yes", "да"), ("n", "н", "no", "нет")
MODES = {
    True: "автор поставил высший балл и принял ответ агентов целиком. Вопросов не задавай, верни status ok. "
          "Варианты и градации возьми из блока «result» без изменений.",
    False: "автор исправляет ответ агентов.",
}


# --- результат запуска ---------------------------------------------------------------

def _read_result(run: RunLog) -> tuple[World, dict, dict]:
    raw, player, verdict = (run.read(n) for n in ("world.json", "player.json", "verdict.json"))
    if raw is None or player is None or verdict is None:
        raise SpotgenError.of("RUN_INCOMPLETE", f"В каталоге запуска нет готового ответа агентов: {run.path}")
    return parse_world(raw), player, verdict


def action_name(action: dict) -> str:
    if action["type"] == "free":
        return action["label"]
    verbs = {"vote": "Голосовать в", "nominate": "Выставить", "shoot": "Стрелять в", "check": "Проверить"}
    return f"{verbs[action['type']]} {action['target']}"


def result_text(player: dict, verdict: dict) -> str:
    grades = {k: (g, c) for k, g, c in verdict["grades"]}
    lines = []
    for o in player["options"]:
        grade, comment = grades[o["id"]]
        mark = " (выбор игрока)" if o["id"] == player["chosen"] else ""
        lines.append(f"[{GRADE_NAMES[grade]}] {action_name(o['action'])}{mark}\n    Речь: {o['text']}\n    Почему: {comment}")
    explanation = verdict["explanation"]
    lines.append(f"\nОбоснование: {explanation['principle']}")
    for key, name in EXTRA_EXPLANATION:
        if explanation.get(key):
            lines.append(f"{name}: {explanation[key]}")
    return "\n".join(lines)


# --- агент ---------------------------------------------------------------------------

def _feedback_text(feedback: dict) -> str:
    lines = [f"Оценка автора: {feedback['score']} из {TOP_SCORE}."]
    if feedback["rationaleOk"]:
        lines.append("Обоснование агентов автор подтвердил.")
    else:
        lines.append(f"Обоснование агентов автор отверг. Правильное обоснование:\n{feedback['rationale']}")
    lines.append(
        f"Правильные варианты решений:\n{feedback['options']}" if feedback["options"]
        else "Варианты агентов автор не менял."
    )
    for item in feedback["clarifications"]:
        lines.append(f"{item['question']}\nОтвет автора: {item['answer']}")
    return "\n\n".join(lines)


def _check(world: World, accepted: bool):
    kind, targets = world.question["type"], legal_targets(world)

    def check(data: dict) -> tuple[Issue, ...]:
        def bad(message: str) -> Issue:
            return Issue("FEEDBACK_OUTPUT", message)

        if data["status"] == "clarify":
            if accepted:
                return (bad("Ответ принят автором целиком: вопросы не нужны, верни status ok"),)
            return () if data.get("questions") else (bad("При status clarify нужны questions"),)
        needed = ("title", "situation", "signs", "principle", "reasoning", "options")
        issues = [bad(f"Не заполнено поле {k}") for k in needed if not data.get(k)]
        options = data.get("options", [])
        if options and not any(o["grade"] == REFERENCE_GRADES[0] for o in options):
            issues.append(bad("Нет варианта с градацией «лучший»"))
        if kind != "free":
            issues += [
                bad(f"Вариант «{o['action']}»: target должен быть одним из {list(targets)}")
                for o in options if o.get("target") not in targets
            ]
        return tuple(issues)
    return check


def ask_agent(world: World, result: str, feedback: dict, client: LlmClient, knowledge: Knowledge) -> dict:
    accepted = feedback["score"] == TOP_SCORE
    view = seal("judge", {"view": hero_view(world)}, world).data["view"]
    user = prompts.render(
        "feedback",
        common=prompts.common_block(knowledge.rules_core),
        norms=prompts.norms_block(),
        mode=MODES[accepted],
        view=json.dumps(view, ensure_ascii=False, indent=2),
        result=result,
        feedback=_feedback_text(feedback),
        question_type=world.question["type"],
        targets=", ".join(map(str, legal_targets(world))) or "любые",
    )
    with empty_dir() as cwd:
        request = LlmRequest("feedback", config.MODEL_FEEDBACK, SYSTEM, user, FEEDBACK_SCHEMA, cwd)
        return client.call(request, _check(world, accepted)).data


def _accepted_content(data: dict, player: dict, verdict: dict) -> dict:
    """При высшем балле решения и обоснование берёт код, а не модель: автор принял именно их."""
    grades = {k: (g, c) for k, g, c in verdict["grades"]}
    options, mistakes = [], []
    for o in player["options"]:
        grade, comment = grades[o["id"]]
        entry = {"action": f"{action_name(o['action'])}. Речь: «{o['text']}»", "comment": comment}
        if GRADE_NAMES[grade] in REFERENCE_GRADES:
            options.append({**entry, "grade": GRADE_NAMES[grade]})
        else:
            mistakes.append(entry)
    explanation = verdict["explanation"]
    reasoning = [f"{name}: {explanation[key]}" for key, name in EXTRA_EXPLANATION if explanation.get(key)]
    return {**data, "principle": explanation["principle"], "reasoning": "\n\n".join(reasoning),
            "options": options, "mistakes": mistakes}


# --- документ ------------------------------------------------------------------------

def _line(text: str) -> str:
    return " ".join(text.split())


def _table_facts(world: World) -> str:
    """Стол глазами героя. Скрытые роли сюда не попадают."""
    view = hero_view(world)

    def compact(value) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(", ", ": "))

    lines = [f"Фаза: {compact(view['phase'])}", f"Герой: {compact(view['hero'])}",
             f"Живые: {', '.join(map(str, living(world)))}"]
    if view["hiddenKnowledge"]:
        lines.append(f"Герой знает: {compact(view['hiddenKnowledge'])}")
    lines += [f"Событие: {compact(e)}" for e in view["publicLog"]]
    lines += [f"Речь: {compact(t)}" for t in view["speechTags"]]
    question = world.question
    lines.append(f"Вопрос ({question['type']}): {_line(question['text'])} {_line(question.get('hint', ''))}".rstrip())
    return "\n".join(f"- {line}" for line in lines)


def build_body(world: World, data: dict) -> str:
    parts = [f"# {_line(data['title'])}", "## Ситуация", _line(data["situation"]),
             "## Когда применять", "\n".join(f"- {_line(s)}" for s in data["signs"]),
             "## Обоснование", f"**Принцип.** {_line(data['principle'])}"]
    parts += [_line(p) for p in data["reasoning"].split("\n\n") if _line(p) and _line(p) != _line(data["principle"])]
    parts.append("## Варианты решений")
    for grade in REFERENCE_GRADES:
        rows = [o for o in data["options"] if o["grade"] == grade]
        if rows:
            parts += [f"### {grade.capitalize()}", "\n".join(f"- **{_line(o['action'])}** — {_line(o['comment'])}" for o in rows)]
    if data.get("mistakes"):
        parts += ["## Ошибки", "\n".join(f"- **{_line(o['action'])}** — {_line(o['comment'])}" for o in data["mistakes"])]
    parts += ["## Стол", _table_facts(world)]
    return "\n\n".join(parts)


def _meta(world: World, data: dict, score: int, run: RunLog) -> dict:
    return {
        "role": world.hero["role"], "topic": world.topic, "question": world.question["type"],
        "alive": len(living(world)), "title": _line(data["title"]), "principle": _line(data["principle"]),
        "situationHash": references.situation_hash(world),
        "source": "accepted" if score == TOP_SCORE else "corrected", "score": score,
        "created": date.today().isoformat(), "run": run.path.name,
    }


# --- сценарий ------------------------------------------------------------------------

def _read_answer(ask: Ask, step) -> str:
    if step.kind != "text":
        return ask(step.text)
    print(f"{step.text}\n(можно несколько строк; пустая строка — конец ввода; «отмена» — выйти без сохранения)")
    lines = []
    while line := ask("> ").strip():
        lines.append(line)
    return "\n".join(lines)


def run_feedback(run: RunLog, ask: Ask, show: bool = True) -> Path | None:
    """Оценка -> (исправления -> уточнения) -> файл эталона. None — автор отказался сохранять."""
    from .feedback_flow import AnswerError, FeedbackSession, Finished

    session = FeedbackSession(run, on_stage=print)
    if show:
        print(session.result)
    step = session.begin()
    while not isinstance(step, Finished):
        if step.preview:
            print("\n" + step.preview)
        try:
            step = session.reply(_read_answer(ask, step))
        except AnswerError as err:
            print(err)
    return step.path
