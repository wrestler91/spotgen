"""Отзыв автора на результат запуска -> эталон. Промпт агента: prompts/feedback.md."""
from __future__ import annotations

import hashlib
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
from .knowledge import Knowledge, empty_dir, load_knowledge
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


class _Cancelled(Exception):
    """Автор ввёл «отмена»."""


# --- результат запуска ---------------------------------------------------------------

def _read_result(run: RunLog) -> tuple[World, dict, dict]:
    raw, player, verdict = (run.read(n) for n in ("world.json", "player.json", "verdict.json"))
    if raw is None or player is None or verdict is None:
        raise SpotgenError.of("RUN_INCOMPLETE", f"В каталоге запуска нет готового ответа агентов: {run.path}")
    return parse_world(raw), player, verdict


def _action_name(action: dict) -> str:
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
        lines.append(f"[{GRADE_NAMES[grade]}] {_action_name(o['action'])}{mark}\n    Речь: {o['text']}\n    Почему: {comment}")
    explanation = verdict["explanation"]
    lines.append(f"\nОбоснование: {explanation['principle']}")
    for key, name in EXTRA_EXPLANATION:
        if explanation.get(key):
            lines.append(f"{name}: {explanation[key]}")
    return "\n".join(lines)


# --- диалог --------------------------------------------------------------------------

def _ask_score(ask: Ask) -> int:
    while True:
        answer = ask(f"\nОценка ответа от 1 до {TOP_SCORE} ({TOP_SCORE} — принять как эталон): ").strip()
        if answer in tuple(str(n) for n in range(1, TOP_SCORE + 1)):
            return int(answer)
        print(f"Нужно число от 1 до {TOP_SCORE}.")


def _ask_yes(ask: Ask, prompt: str) -> bool:
    while True:
        answer = ask(prompt).strip().casefold()
        if answer in YES + NO:
            return answer in YES
        print("Ответь «да» или «нет».")


def _ask_text(ask: Ask, prompt: str, required: bool) -> str:
    """Многострочный ответ: ввод заканчивается пустой строкой."""
    while True:
        print(f"{prompt}\n(можно несколько строк; пустая строка — конец ввода; «отмена» — выйти без сохранения)")
        lines = []
        while line := ask("> ").strip():
            lines.append(line)
        if len(lines) == 1 and lines[0].casefold().strip(" .!?«»\"") == CANCEL:
            raise _Cancelled
        if lines or not required:
            return "\n".join(lines)
        print("Здесь нужен текст.")


def _collect(ask: Ask) -> dict:
    score = _ask_score(ask)
    if score == TOP_SCORE:
        return {"score": score, "rationaleOk": True, "rationale": "", "options": "", "clarifications": []}
    confirmed = _ask_yes(ask, "Обоснование верное? [да/нет]: ")
    rationale = "" if confirmed else _ask_text(ask, "Напиши правильное обоснование.", True)
    options = _ask_text(
        ask, "Напиши правильные варианты решений: какой лучший, хороший, нормальный. "
             "Пустой ответ — оставить варианты агентов.", False)
    return {"score": score, "rationaleOk": confirmed, "rationale": rationale, "options": options, "clarifications": []}


def _draft(run: RunLog, result_id: str, ask: Ask) -> dict:
    """Отзыв автора; введённое раньше по этому же результату можно не набирать заново."""
    saved = run.read(DRAFT_FILE)
    if saved and saved["resultId"] == result_id and _ask_yes(
        ask, f"Есть сохранённый отзыв (оценка {saved['feedback']['score']}). Продолжить с ним? [да/нет]: "
    ):
        return saved["feedback"]
    return _collect(ask)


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


def _ask_agent(world: World, result: str, feedback: dict, client: LlmClient, knowledge: Knowledge) -> dict:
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
        entry = {"action": f"{_action_name(o['action'])}. Речь: «{o['text']}»", "comment": comment}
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

def run_feedback(run: RunLog, ask: Ask, show: bool = True) -> Path | None:
    """Оценка -> (исправления -> уточнения) -> файл эталона. None — автор отказался сохранять."""
    try:
        return _run(run, ask, show)
    except _Cancelled:
        return None


def _run(run: RunLog, ask: Ask, show: bool) -> Path | None:
    world, player, verdict = _read_result(run)
    result = result_text(player, verdict)
    if show:
        print(result)
    result_id = hashlib.sha256(result.encode("utf-8")).hexdigest()[:16]
    feedback = _draft(run, result_id, ask)

    def remember() -> None:
        run.write(DRAFT_FILE, {"resultId": result_id, "feedback": feedback})

    remember()
    same = references.find_same(world)
    if same and not _ask_yes(ask, f"Для этой ситуации уже есть эталон {same.path}. Заменить его? [да/нет]: "):
        return None
    knowledge = load_knowledge()
    client = LlmClient(LlmClient.call_budget(MAX_ROUNDS), run)
    for _ in range(MAX_ROUNDS):
        print("Агент разбирает отзыв…")
        data = _ask_agent(world, result, feedback, client, knowledge)
        if data["status"] == "clarify":
            added = [
                {"question": f"Вопрос агента: {q}", "answer": _ask_text(ask, f"\nУточнение: {q}", True)}
                for q in data["questions"]
            ]
        else:
            accepted = feedback["score"] == TOP_SCORE
            if accepted:
                data = _accepted_content(data, player, verdict)
            body = build_body(world, data)
            print("\n" + body.split("\n\n## Стол")[0])
            fix = "" if accepted else _ask_text(
                ask, "\nПустой ответ — перейти к сохранению. Иначе напиши, что исправить.", False
            )
            if not fix:
                meta = _meta(world, data, feedback["score"], run)
                target = references.planned_path(meta, same)
                if not _ask_yes(ask, f"\nСохранить эталон в {target}? [да/нет]: "):
                    return None
                return references.save_reference(meta, body, same)
            draft = json.dumps({k: v for k, v in data.items() if k != "status"}, ensure_ascii=False)
            added = [{"question": f"Автор прочитал эталон, который ты составил:\n{draft}\nИ просит его исправить.", "answer": fix}]
        feedback = {**feedback, "clarifications": [*feedback["clarifications"], *added]}
        remember()
    raise SpotgenError.of("FEEDBACK_ROUNDS", f"Отзыв не разобран за {MAX_ROUNDS} кругов; введённое сохранено в {run.path / DRAFT_FILE}")
