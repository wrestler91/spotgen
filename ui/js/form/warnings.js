import { el } from "../dom.js";
import { UI, fieldLabel, presenceMessage } from "../strings.js";

const MISSING_CLASS = "is-missing";

// Поле без этапа показывается обычным текстом.
function caption(field, open) {
  if (!open) return el("span", "warning-field", fieldLabel(field));
  const link = el("button", "warning-link", fieldLabel(field));
  link.type = "button";
  link.addEventListener("click", open);
  return link;
}

function item(kind, field, message, example, open) {
  const row = el("li", `warning warning-${kind}`);
  row.append(caption(field, open), el("span", "warning-text", message));
  if (example) row.append(el("span", "warning-example", `Например: ${example}`));
  return row;
}

export function focusField(root, field) {
  const target = root.querySelector(`[data-field="${CSS.escape(field)}"]`);
  if (!target) return;
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  target.scrollIntoView({ block: "center", behavior: still ? "auto" : "smooth" });
  target.querySelector(":is(select, input, textarea, button):not(:disabled)")?.focus({ preventScroll: true });
}

export function highlight(root, fields) {
  root.querySelectorAll(`.${MISSING_CLASS}`).forEach((node) => node.classList.remove(MISSING_CLASS));
  for (const field of fields) {
    root.querySelectorAll(`[data-field="${CSS.escape(field)}"]`).forEach((node) => node.classList.add(MISSING_CLASS));
  }
}

// report: {missing, errors, warnings}, каждое — список {field, message, example?};
// linkFor(field) — обработчик перехода к полю или null.
export function renderWarnings(container, report, linkFor) {
  const groups = [["missing", report.missing], ["error", report.errors], ["warn", report.warnings]];
  const rows = groups.flatMap(([kind, list]) => (list ?? []).map((i) => item(kind, i.field, i.message, i.example, linkFor(i.field))));
  container.replaceChildren();
  container.hidden = rows.length === 0;
  if (rows.length === 0) return;
  container.append(el("h3", "warnings-title", UI.warningsTitle), el("ul", "warning-list"));
  container.lastChild.append(...rows);
}

export function presenceReport(issues) {
  return { missing: issues.map((i) => ({ field: i.field, message: presenceMessage(i.field, i.detail) })), errors: [], warnings: [] };
}
