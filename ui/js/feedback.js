// Отзыв под ответом. Состояние диалога держит сервер, страница только рисует.
import { button, el, textArea } from "./dom.js";
import { FEEDBACK } from "./strings.js";

const SCORES = [1, 2, 3, 4, 5];
const TOP_SCORE = 5;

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

// Набранный ответ живёт в состоянии страницы: перерисовка вкладки его не теряет.
function textControls(ask, handlers) {
  const area = textArea(handlers.draft, ask.required ? "" : FEEDBACK.emptyOk, handlers.onDraft, "feedback-text", 5);
  const row = el("div", "actions-inline");
  row.append(button(FEEDBACK.send, () => handlers.send(area.value), "btn btn-primary", "answer-send"));
  return [area, row];
}

export function renderAsk(container, ask, error, handlers) {
  const body = [];
  if (ask.preview) body.push(el("pre", "preview", ask.preview));
  body.push(el("p", "prompt", promptText(ask)));
  if (ask.kind === "text") body.push(...textControls(ask, handlers));
  else body.push(controls(ask, handlers.send));
  if (error) body.push(el("p", "notice-inline", error));
  body.push(button(FEEDBACK.cancel, handlers.cancel, "btn btn-quiet", "feedback-cancel"));
  container.append(el("h2", "panel-title", FEEDBACK.title), ...body);
}

function outcomeText(outcome) {
  if (outcome.outcome === "saved") return `${FEEDBACK.saved}${outcome.path}`;
  return outcome.outcome === "skipped" ? FEEDBACK.skipped : FEEDBACK.cancelled;
}

export function renderStart(container, handlers) {
  const row = el("div", "actions-inline");
  row.append(button(FEEDBACK.start, handlers.start, "btn btn-primary", "feedback-start"), button(FEEDBACK.skip, handlers.skip, "btn btn-quiet", "feedback-skip"));
  container.append(el("h2", "panel-title", FEEDBACK.title), row);
}

export function renderOutcome(container, outcome, canRestart, handlers) {
  container.append(el("h2", "panel-title", FEEDBACK.title), el("p", "outcome", outcomeText(outcome)));
  if (outcome.outcome === "cancelled" && canRestart) {
    container.append(button(FEEDBACK.back, handlers.start, "btn", "feedback-back"));
  }
}
