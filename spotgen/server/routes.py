"""Обработчики API: (состояние, тело запроса) -> (код, конверт ответа)."""
from __future__ import annotations

from .. import config, formspec
from ..errors import Issue, SpotgenError
from ..feedback_flow import AnswerError, Ask, FeedbackSession, Finished
from ..knowledge import load_knowledge
from ..llm import LlmClient
from ..normalizer import normalize
from ..pipeline import analyze, planned_total
from ..runlog import RunLog
from ..selftest import ensure_selftest
from ..world import parse_world
from .jobs import JobProgress
from .payloads import analysis_summary, ask_payload, finished_payload
from .state import WebState

Reply = tuple[int, dict]
SELFTEST_CALLS = 40
DROPPED_PREFIX = "ВЫВЕДЕНО: "


def ok(data, status: int = 200) -> Reply:
    return status, {"ok": True, "data": data}


def fail(issues: list[dict], status: int) -> Reply:
    return status, {"ok": False, "issues": issues}


def get_session(state: WebState, body: dict) -> Reply:
    return ok({"token": state.token})


def get_meta(state: WebState, body: dict) -> Reply:
    return ok(formspec.meta())


def get_state(state: WebState, body: dict) -> Reply:
    return ok(state.snapshot())


def require_form(body: dict) -> dict:
    form = body.get("form")
    if not isinstance(form, dict):
        raise SpotgenError.of("BAD_INPUT", "Нужно поле form с моделью формы")
    return form


def post_form_check(state: WebState, body: dict) -> Reply:
    return ok(formspec.check_form(require_form(body)).to_dict())


def _field_dicts(check: formspec.FormCheck) -> list[dict]:
    return [i.to_dict() for i in (*check.missing, *check.errors)]


def _submit(state: WebState, kind: str, work) -> Reply:
    return ok({"job": state.jobs.submit(kind, work).to_dict()}, 202)


def _require_idle(state: WebState) -> None:
    job = state.jobs.current()
    if job and job.status == "running":
        raise SpotgenError.of("JOB_BUSY", f"Уже выполняется задача: {job.kind}")


# --- текст -> форма ----------------------------------------------------------------------

def _normalize_input(body: dict) -> tuple[str, str]:
    text, role = body.get("text"), body.get("role")
    if not isinstance(text, str) or not text.strip():
        raise SpotgenError.of("BAD_INPUT", "Нужен непустой текст ситуации")
    if len(text.encode("utf-8")) > config.MAX_INPUT_BYTES:
        raise SpotgenError.of("BAD_INPUT", f"Текст больше {config.MAX_INPUT_BYTES} байт")
    if role not in config.ROLES:
        raise SpotgenError.of("BAD_INPUT", "Выбери роль героя из списка")
    return text, role


def _normalize_work(text: str, role: str):
    def work(progress: JobProgress) -> dict:
        progress.stage("selftest")
        ensure_selftest(LlmClient(SELFTEST_CALLS))
        run = RunLog.create("normalize")
        progress.plan(1)
        progress.stage("normalizer")
        client = LlmClient(LlmClient.call_budget(1), run, progress.observe)
        try:
            strict, notes = normalize(text, role, client, load_knowledge())
        except SpotgenError as err:
            raise _keep_run(err, run)
        run.write("normalized.json", strict)
        form, form_notes = formspec.strict_to_form(strict, role)
        check = formspec.check_form(form)
        run.remove()
        return {
            "form": form,
            "dropped": [n for n in notes if not n.startswith(DROPPED_PREFIX)],
            "inferred": [n.removeprefix(DROPPED_PREFIX) for n in notes if n.startswith(DROPPED_PREFIX)],
            "notes": list(form_notes),
            "check": check.to_dict(),
        }
    return work


def post_normalize(state: WebState, body: dict) -> Reply:
    text, role = _normalize_input(body)
    return _submit(state, "normalize", _normalize_work(text, role))


# --- анализ ------------------------------------------------------------------------------

REPLAY_FROM_PLAYER = ("FLAT_GRADES", "NO_BEST_OPTION")


def _keep_run(err: SpotgenError, run: RunLog, resume: bool = False) -> SpotgenError:
    """Каталог запуска остаётся; в последней ошибке сказано, где он и как продолжить."""
    hint = f" Каталог запуска: {run.path}."
    *rest, last = err.issues
    if resume and (run.path / "world.json").is_file():
        hint += f" Продолжить: python3 -m spotgen analyze {run.path / 'world.json'} --resume {run.path}"
        if last.code in REPLAY_FROM_PLAYER:  # иначе resume читает прежние ответы и даёт ту же ошибку
            hint += " --from player"
    return type(err)(*rest, Issue(last.code, last.message + hint, last.file))


def _analyze_work(state: WebState, strict: dict):
    def work(progress: JobProgress) -> dict:
        progress.stage("selftest")
        ensure_selftest(LlmClient(SELFTEST_CALLS))
        world = parse_world(strict)
        run = RunLog.create("analyze")
        progress.plan(planned_total(world, False, config.JUDGE_SAMPLES))
        try:
            result = analyze(
                world, run, config.JUDGE_SAMPLES, observer=progress.observe,
                on_stage=lambda key, _: progress.stage(key),
            )
        except SpotgenError as err:  # UsageLimitError сохраняет класс и код
            raise _keep_run(err, run, resume=True)
        summary = analysis_summary(result, run)
        state.set_analysis(run, summary)
        return summary
    return work


def post_analyze(state: WebState, body: dict) -> Reply:
    check = formspec.check_form(require_form(body))
    if not check.ok:
        return 422, {"ok": False, "issues": _field_dicts(check), "check": check.to_dict()}
    if check.warnings and body.get("acceptWarnings") is not True:
        return 409, {
            "ok": False, "check": check.to_dict(),
            "issues": [{"code": "WARNINGS_UNCONFIRMED", "message": "Есть предупреждения: подтверди продолжение"}],
        }
    return _submit(state, "analyze", _analyze_work(state, check.strict))


# --- отзыв -------------------------------------------------------------------------------

def _require_session(state: WebState) -> FeedbackSession:
    if state.feedback is None:
        raise SpotgenError.of("NO_FEEDBACK", "Отзыв не начат")
    return state.feedback


def _settle(state: WebState, step: Ask | Finished) -> dict:
    """Применяет шаг диалога к состоянию страницы и возвращает его для ответа задачи."""
    if isinstance(step, Ask):
        payload = ask_payload(step)
        state.set_feedback(state.feedback, payload, None)
        return {"ask": payload}
    outcome = finished_payload(step)
    if step.outcome == "saved":  # эталон записан: логи больше не нужны
        state.run.remove()
        state.clear_run()
    state.set_feedback(None, None, outcome)
    return {"outcome": outcome}


def post_feedback_start(state: WebState, body: dict) -> Reply:
    if state.run is None:
        raise SpotgenError.of("NO_RUN", "Нет готового ответа агентов")

    def work(progress: JobProgress) -> dict:
        ensure_selftest(LlmClient(SELFTEST_CALLS))
        session = FeedbackSession(
            state.run, observer=progress.observe, on_stage=lambda _: progress.stage("feedback-agent"),
        )
        state.set_feedback(session, None, None)
        return {"result": session.result, **_settle(state, session.begin())}
    return _submit(state, "feedback", work)


def post_feedback_answer(state: WebState, body: dict) -> Reply:
    session = _require_session(state)
    value = body.get("value")
    if not isinstance(value, str):
        raise SpotgenError.of("BAD_INPUT", "Нужно поле value со строкой")

    def work(progress: JobProgress) -> dict:
        try:
            return _settle(state, session.reply(value))
        except AnswerError as err:
            return {"ask": state.ask, "error": str(err)}
    return _submit(state, "feedback", work)


def post_feedback_cancel(state: WebState, body: dict) -> Reply:
    session = _require_session(state)
    _require_idle(state)
    return ok(_settle(state, session.cancel()))


def post_feedback_skip(state: WebState, body: dict) -> Reply:
    if state.run is None:
        raise SpotgenError.of("NO_RUN", "Нет запуска, который можно пропустить")
    _require_idle(state)
    state.run.remove()
    state.clear_run()
    outcome = {"outcome": "skipped", "path": None}
    state.set_feedback(None, None, outcome)
    return ok({"outcome": outcome})


GET_ROUTES = {"/api/session": get_session, "/api/meta": get_meta, "/api/state": get_state}
POST_ROUTES = {
    "/api/form/check": post_form_check,
    "/api/normalize": post_normalize,
    "/api/analyze": post_analyze,
    "/api/feedback/start": post_feedback_start,
    "/api/feedback/answer": post_feedback_answer,
    "/api/feedback/cancel": post_feedback_cancel,
    "/api/feedback/skip": post_feedback_skip,
}
