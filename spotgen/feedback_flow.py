"""Диалог отзыва автора как конечный автомат: шаг возвращает следующий вопрос или итог."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from . import feedback, references
from .errors import SpotgenError
from .knowledge import Knowledge, load_knowledge
from .llm import LlmClient, Observer
from .runlog import RunLog
from .world import World

AgentFn = Callable[[World, str, dict, LlmClient, Knowledge], dict]


@dataclass(frozen=True)
class Ask:
    key: str        # resume_draft | score | rationale_ok | rationale | options | replace | clarify | fix | save
    kind: str       # score | yes_no | text
    text: str       # приглашение для терминала
    required: bool = False
    detail: str = ""    # оценка черновика, путь эталона, вопрос агента
    preview: str = ""   # тело эталона без «## Стол»


@dataclass(frozen=True)
class Finished:
    outcome: str    # "saved" | "cancelled"
    path: Path | None


Next = Ask | Finished


class AnswerError(ValueError):
    """Ответ не подходит; тот же вопрос остаётся активным."""


@dataclass(frozen=True)
class FlowState:
    feedback: dict
    pending: Ask | None = None
    same: object | None = None
    questions: tuple[str, ...] = ()
    added: tuple[dict, ...] = ()
    data: dict | None = None
    body: str = ""
    meta: dict | None = None
    rounds: int = 0


def _silent(_: str) -> None:
    return None


def _score_ask() -> Ask:
    top = feedback.TOP_SCORE
    return Ask("score", "score", f"\nОценка ответа от 1 до {top} ({top} — принять как эталон): ")


def _text_ask(key: str, text: str, required: bool, detail: str = "", preview: str = "") -> Ask:
    return Ask(key, "text", text, required, detail, preview)


def _yes_no(key: str, text: str, detail: str = "", preview: str = "") -> Ask:
    return Ask(key, "yes_no", text, False, detail, preview)


def _parse_text(answer: str, required: bool) -> str | None:
    """Текст ответа; None — автор ввёл «отмена»."""
    lines = [line.strip() for line in answer.splitlines() if line.strip()]
    if len(lines) == 1 and lines[0].casefold().strip(" .!?«»\"") == feedback.CANCEL:
        return None
    if not lines and required:
        raise AnswerError("Здесь нужен текст.")
    return "\n".join(lines)


def _parse_yes(answer: str) -> bool:
    value = answer.strip().casefold()
    if value not in feedback.YES + feedback.NO:
        raise AnswerError("Ответь «да» или «нет».")
    return value in feedback.YES


def _parse_score(answer: str) -> int:
    value = answer.strip()
    if value not in tuple(str(n) for n in range(1, feedback.TOP_SCORE + 1)):
        raise AnswerError(f"Нужно число от 1 до {feedback.TOP_SCORE}.")
    return int(value)


CANCELLED = Finished("cancelled", None)


class FeedbackSession:
    def __init__(
        self, run: RunLog, agent: AgentFn = feedback.ask_agent,
        observer: Observer | None = None, on_stage: Callable[[str], None] = _silent,
    ):
        self._run = run
        self._agent = agent
        self._on_stage = on_stage
        self._world, self._player, self._verdict = feedback._read_result(run)
        self.result = feedback.result_text(self._player, self._verdict)
        self._result_id = hashlib.sha256(self.result.encode("utf-8")).hexdigest()[:16]
        self._client = LlmClient(LlmClient.call_budget(feedback.MAX_ROUNDS), run, observer)
        self._knowledge: Knowledge | None = None
        self._state = FlowState(feedback={})

    # --- публичный интерфейс ---

    def begin(self) -> Next:
        saved = self._run.read(feedback.DRAFT_FILE)
        if saved and saved["resultId"] == self._result_id:
            score = saved["feedback"]["score"]
            return self._ask(_yes_no(
                "resume_draft",
                f"Есть сохранённый отзыв (оценка {score}). Продолжить с ним? [да/нет]: ", str(score),
            ))
        return self._ask(_score_ask())

    def reply(self, answer: str) -> Next:
        ask = self._state.pending
        if ask is None:
            raise SpotgenError.of("NO_PENDING", "Нет вопроса, на который можно ответить")
        return getattr(self, f"_on_{ask.key}")(answer)

    def cancel(self) -> Finished:
        return CANCELLED

    # --- состояние ---

    def _ask(self, ask: Ask, **changes) -> Ask:
        self._state = replace(self._state, pending=ask, **changes)
        return ask

    def _update(self, **changes) -> None:
        self._state = replace(self._state, **changes)

    def _remember(self) -> None:
        self._run.write(feedback.DRAFT_FILE, {"resultId": self._result_id, "feedback": self._state.feedback})

    # --- сбор отзыва ---

    def _on_resume_draft(self, answer: str) -> Next:
        if _parse_yes(answer):
            self._update(feedback=self._saved_feedback())
            return self._feedback_ready()
        return self._ask(_score_ask())

    def _saved_feedback(self) -> dict:
        return self._run.read(feedback.DRAFT_FILE)["feedback"]

    def _on_score(self, answer: str) -> Next:
        score = _parse_score(answer)
        self._update(feedback={
            "score": score, "rationaleOk": True, "rationale": "", "options": "", "clarifications": [],
        })
        if score == feedback.TOP_SCORE:
            return self._feedback_ready()
        return self._ask(_yes_no("rationale_ok", "Обоснование верное? [да/нет]: "))

    def _on_rationale_ok(self, answer: str) -> Next:
        confirmed = _parse_yes(answer)
        self._update(feedback={**self._state.feedback, "rationaleOk": confirmed})
        if confirmed:
            return self._ask_options()
        return self._ask(_text_ask("rationale", "Напиши правильное обоснование.", True))

    def _on_rationale(self, answer: str) -> Next:
        text = _parse_text(answer, True)
        if text is None:
            return CANCELLED
        self._update(feedback={**self._state.feedback, "rationale": text})
        return self._ask_options()

    def _ask_options(self) -> Ask:
        return self._ask(_text_ask(
            "options",
            "Напиши правильные варианты решений: какой лучший, хороший, нормальный. "
            "Пустой ответ — оставить варианты агентов.", False,
        ))

    def _on_options(self, answer: str) -> Next:
        text = _parse_text(answer, False)
        if text is None:
            return CANCELLED
        self._update(feedback={**self._state.feedback, "options": text})
        return self._feedback_ready()

    def _feedback_ready(self) -> Next:
        self._remember()
        same = references.find_same(self._world)
        self._update(same=same)
        if same:
            return self._ask(_yes_no(
                "replace", f"Для этой ситуации уже есть эталон {same.path}. Заменить его? [да/нет]: ",
                str(same.path),
            ))
        return self._agent_round()

    def _on_replace(self, answer: str) -> Next:
        return self._agent_round() if _parse_yes(answer) else CANCELLED

    # --- агент ---

    def _agent_round(self) -> Next:
        state = self._state
        if state.rounds >= feedback.MAX_ROUNDS:
            raise SpotgenError.of(
                "FEEDBACK_ROUNDS",
                f"Отзыв не разобран за {feedback.MAX_ROUNDS} кругов; "
                f"введённое сохранено в {self._run.path / feedback.DRAFT_FILE}",
            )
        if self._knowledge is None:
            self._knowledge = load_knowledge()
        self._on_stage("Агент разбирает отзыв…")
        self._update(rounds=state.rounds + 1)
        data = self._agent(self._world, self.result, state.feedback, self._client, self._knowledge)
        if data["status"] == "clarify":
            self._update(questions=tuple(data["questions"]), added=())
            return self._next_question()
        return self._show_reference(data)

    def _next_question(self) -> Ask:
        question = self._state.questions[len(self._state.added)]
        return self._ask(_text_ask("clarify", f"\nУточнение: {question}", True, question))

    def _on_clarify(self, answer: str) -> Next:
        text = _parse_text(answer, True)
        if text is None:
            return CANCELLED
        state = self._state
        question = state.questions[len(state.added)]
        added = (*state.added, {"question": f"Вопрос агента: {question}", "answer": text})
        self._update(added=added)
        if len(added) < len(state.questions):
            return self._next_question()
        return self._continue_with(added)

    def _continue_with(self, added: tuple[dict, ...]) -> Next:
        fb = self._state.feedback
        self._update(feedback={**fb, "clarifications": [*fb["clarifications"], *added]}, questions=(), added=())
        self._remember()
        return self._agent_round()

    def _show_reference(self, data: dict) -> Next:
        fb = self._state.feedback
        accepted = fb["score"] == feedback.TOP_SCORE
        if accepted:
            data = feedback._accepted_content(data, self._player, self._verdict)
        body = feedback.build_body(self._world, data)
        preview = body.split("\n\n## Стол")[0]
        self._update(data=data, body=body)
        if accepted:
            return self._ask_save(preview)
        return self._ask(_text_ask(
            "fix", "\nПустой ответ — перейти к сохранению. Иначе напиши, что исправить.", False, preview=preview,
        ))

    def _on_fix(self, answer: str) -> Next:
        fix = _parse_text(answer, False)
        if fix is None:
            return CANCELLED
        if fix:
            data = self._state.data
            draft = json.dumps({k: v for k, v in data.items() if k != "status"}, ensure_ascii=False)
            return self._continue_with((
                {"question": f"Автор прочитал эталон, который ты составил:\n{draft}\nИ просит его исправить.",
                 "answer": fix},
            ))
        return self._ask_save("")

    # --- сохранение ---

    def _ask_save(self, preview: str) -> Ask:
        state = self._state
        meta = feedback._meta(self._world, state.data, state.feedback["score"], self._run)
        target = references.planned_path(meta, state.same)
        return self._ask(
            _yes_no("save", f"\nСохранить эталон в {target}? [да/нет]: ", str(target), preview), meta=meta,
        )

    def _on_save(self, answer: str) -> Next:
        if not _parse_yes(answer):
            return CANCELLED
        state = self._state
        path = references.save_reference(state.meta, state.body, state.same)
        self._update(pending=None)
        return Finished("saved", path)
