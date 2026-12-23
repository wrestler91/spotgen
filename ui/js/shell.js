// Постоянная часть страницы: шапка и кнопка «Дальше». Узлы создаются один раз.
import { button, el } from "./dom.js";
import { UI, format } from "./strings.js";

// handlers: {onText, onRoles, onClear, onAnalyze}; update({textOpen, rolesOpen, busy}).
export function createHeader(root, handlers) {
  const text = button(UI.actions.text, handlers.onText, "btn", "head-text");
  const roles = button(UI.actions.hideRoles, handlers.onRoles, "btn", "head-roles");
  const clear = button(UI.actions.clearDraft, handlers.onClear, "btn btn-quiet", "head-clear");
  const analyze = button(UI.actions.analyze, handlers.onAnalyze, "btn btn-primary", "act-analyze");
  const actions = el("div", "shell-actions");
  actions.append(text, roles, clear, analyze);
  root.append(el("h1", "shell-title", UI.title), actions);
  return ({ textOpen, rolesOpen, busy }) => {
    text.setAttribute("aria-expanded", String(textOpen));
    roles.setAttribute("aria-pressed", String(!rolesOpen));
    clear.disabled = busy;
    analyze.disabled = busy;
  };
}

// update(step | null): следующий этап; на последнем кнопки нет.
export function createNext(root, onPick) {
  let target = null;
  const node = button("", () => onPick(target), "btn btn-primary btn-next", "act-next");
  root.append(node);
  return (step) => {
    target = step?.id ?? null;
    node.hidden = !step;
    const label = step ? format(UI.actions.next, { step: step.label }) : "";
    if (node.textContent !== label) node.textContent = label;
  };
}
