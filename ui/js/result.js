// Вкладка «Результат»: ход анализа, ошибка с повтором, ответ агентов и отзыв под ним.
import { renderAnswer } from "./answer.js";
import { button, el } from "./dom.js";
import { renderAsk, renderOutcome, renderStart } from "./feedback.js";
import { renderJob, showError } from "./progress.js";
import { RESULT, format } from "./strings.js";

const EXPLAINED = Object.freeze({ FLAT_GRADES: RESULT.flatGrades, NO_BEST_OPTION: RESULT.noBestOption });

function note(text, className = "block-note") {
  return el("p", className, text);
}

function errorPart({ issues, job }, handlers) {
  const holder = el("div", "result-error");
  showError(holder, issues);
  const explained = issues.map((i) => EXPLAINED[i.code]).filter(Boolean).map((text) => note(text, "notice-inline"));
  const total = job?.total ?? 0;
  const label = total > 0 ? format(RESULT.retryCalls, { total }) : RESULT.retry;
  const retry = button(label, handlers.retry, "btn btn-primary", "result-retry");
  retry.disabled = handlers.busy;
  return [...explained, holder, retry];
}

// Ход или ошибка действия отзыва — под ответом, чтобы ответ оставался виден.
function feedbackStatus({ job }, stepIssues) {
  const holder = el("div", "result-step");
  if (job?.kind === "feedback" && job.status === "running") renderJob(holder, job);
  else if (job?.kind === "feedback") showError(holder, job.issues ?? []);
  else if (stepIssues.length) showError(holder, stepIssues);
  return holder;
}

function feedbackPart(data, feedback, handlers) {
  const box = el("div", "result-feedback");
  const { ask, outcome } = data.feedback;
  if (ask) renderAsk(box, ask, data.askError, feedback);
  else if (outcome) renderOutcome(box, outcome, data.canRestart, feedback);
  else if (data.canRestart) renderStart(box, feedback);
  if (handlers.busy) box.querySelectorAll("button").forEach((node) => { node.disabled = true; });
  return box;
}

/**
 * data — resultState плюс {feedback: {ask, outcome}, canRestart, askError, stepIssues};
 * handlers — {retry, busy, feedback: {start, skip, send, cancel, draft, onDraft}}.
 */
export function renderResult(container, data, handlers) {
  if (data.kind === "loading") {
    const holder = el("div", "job-view");
    renderJob(holder, data.job);
    container.append(holder);
    return;
  }
  if (data.kind === "error") container.append(...errorPart(data, handlers));
  if (data.origin === "changed") container.append(note(RESULT.changed, "notice-inline"));
  if (data.origin === "unknown") container.append(note(RESULT.unknown, "notice-inline"));
  if (data.answer) renderAnswer(container, data.answer);
  else if (data.kind === "ready") container.append(note(RESULT.gone));
  if (data.answer || data.feedback.outcome || data.feedback.ask) {
    container.append(feedbackPart(data, handlers.feedback, handlers), feedbackStatus(data, data.stepIssues));
  }
}
