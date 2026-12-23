import { apiPost } from "./api.js";
import { button, el, textArea } from "./dom.js";
import { showError, watchJob } from "./progress.js";
import { FEEDBACK } from "./strings.js";

const SCORES = [1, 2, 3, 4, 5];
const TOP_SCORE = 5;

// ctx: {panel, progress, onChange(state)}; состояние показа держит сервер, страница только рисует.
function promptText(ask) {
  return (FEEDBACK.prompts[ask.key] ?? "").replace("{detail}", ask.detail);
}

function controls(ask, send) {
  const row = el("div", "actions-inline");
  if (ask.kind === "score") {
    for (const n of SCORES) {
      row.append(button(n === TOP_SCORE ? `${n} — ${FEEDBACK.topScore}` : String(n), () => send(String(n)), "btn btn-score", `score-${n}`));
    }
  } else if (ask.kind === "yes_no") {
    row.append(button(FEEDBACK.yes, () => send("да"), "btn btn-primary", "answer-yes"), button(FEEDBACK.no, () => send("нет"), "btn", "answer-no"));
  }
  return row;
}

function textControls(ask, send) {
  const area = textArea("", ask.required ? "" : FEEDBACK.emptyOk, () => {}, "feedback-text", 5);
  const row = el("div", "actions-inline");
  row.append(button(FEEDBACK.send, () => send(area.value), "btn btn-primary", "answer-send"));
  return [area, row];
}

function renderAsk(panel, ask, error, handlers) {
  const body = [];
  if (ask.preview) body.push(el("pre", "preview", ask.preview));
  body.push(el("p", "prompt", promptText(ask)));
  if (ask.kind === "text") body.push(...textControls(ask, handlers.send));
  else body.push(controls(ask, handlers.send));
  if (error) body.push(el("p", "notice-inline", error));
  body.push(button(FEEDBACK.cancel, handlers.cancel, "btn btn-quiet", "feedback-cancel"));
  panel.replaceChildren(el("h2", "panel-title", FEEDBACK.title), ...body);
  panel.querySelector(".panel-title").id = "feedback-heading";
}

function outcomeText(outcome) {
  if (outcome.outcome === "saved") return `${FEEDBACK.saved}${outcome.path}`;
  return outcome.outcome === "skipped" ? FEEDBACK.skipped : FEEDBACK.cancelled;
}

export function renderStart(panel, canStart, handlers) {
  panel.hidden = !canStart;
  if (!canStart) return;
  const row = el("div", "actions-inline");
  row.append(button(FEEDBACK.start, handlers.start, "btn btn-primary", "feedback-start"), button(FEEDBACK.skip, handlers.skip, "btn btn-quiet", "feedback-skip"));
  panel.replaceChildren(el("h2", "panel-title", FEEDBACK.title), row);
  panel.querySelector(".panel-title").id = "feedback-heading";
}

export function renderOutcome(panel, outcome, canRestart, handlers) {
  panel.hidden = false;
  const items = [el("h2", "panel-title", FEEDBACK.title), el("p", "outcome", outcomeText(outcome))];
  if (outcome.outcome === "cancelled" && canRestart) items.push(button(FEEDBACK.back, handlers.start, "btn", "feedback-back"));
  panel.replaceChildren(...items);
  panel.querySelector(".panel-title").id = "feedback-heading";
}

// Запускает действие на сервере, ждёт задачу и отдаёт её результат.
export async function runStep(path, body, progress) {
  const reply = await apiPost(path, body);
  if (!reply.ok) {
    showError(progress, reply.issues);
    return null;
  }
  if (!reply.data.job) return reply.data;
  const job = await watchJob(progress);
  return job.status === "done" ? job.result : null;
}

export { renderAsk };
