import { el } from "./dom.js";
import { ANSWER, GRADE_LABEL } from "./strings.js";

function optionCard(option) {
  const card = el("article", `option option-${option.grade}`);
  const head = el("header", "option-head");
  head.append(el("span", `grade grade-${option.grade}`, GRADE_LABEL[option.grade] ?? option.grade), el("strong", "option-action", option.action));
  if (option.chosen) head.append(el("span", "option-chosen", ANSWER.chosen));
  card.append(head, el("p", "option-line", `${ANSWER.speech}: ${option.text}`), el("p", "option-line option-why", `${ANSWER.why}: ${option.comment}`));
  return card;
}

export function renderAnswer(container, summary) {
  container.hidden = false;
  const title = el("h2", "panel-title", ANSWER.title);
  title.id = "answer-heading";
  const list = el("div", "option-list");
  list.append(...summary.options.map(optionCard));
  const explanation = el("dl", "explanation");
  for (const key of ["principle", "calculation", "typicalMistake"]) {
    if (summary.explanation[key]) explanation.append(el("dt", "", ANSWER[key]), el("dd", "", summary.explanation[key]));
  }
  explanation.append(el("dt", "", ANSWER.difficulty), el("dd", "", summary.difficulty));
  container.replaceChildren(title, list, explanation);
  if (summary.disagreement) container.append(el("p", "notice-inline", `${ANSWER.disagreement}: ${summary.reasons.join("; ")}`));
  container.append(el("p", "block-note", `${ANSWER.calls}${summary.callCount}`));
}

export function hideAnswer(container) {
  container.hidden = true;
  container.replaceChildren();
}

