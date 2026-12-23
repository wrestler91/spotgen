// Общие элементы панели протокола: строки-переключатели и группы кнопок.
import { button, el } from "../dom.js";

// Строка протокола: короткий ключ, что это, значение. Активная строка решает, что делает клик по месту.
export function protocolRow({ key, mark, text, value = "", active = false, onClick }) {
  const node = button("", onClick, "proto-row", key);
  node.setAttribute("aria-pressed", String(active));
  node.append(el("span", "proto-mark", mark), el("span", "proto-text", text), el("strong", "proto-value", value));
  return node;
}

// items: [{value, label}]
export function chips(items, current, onPick, keyPrefix) {
  const group = el("div", "chips");
  for (const { value, label } of items) {
    const node = button(label, () => onPick(value), "chip-btn", `${keyPrefix}-${value}`);
    node.setAttribute("aria-pressed", String(value === current));
    group.append(node);
  }
  return group;
}

export function fieldBox(field, ...nodes) {
  const box = el("div", "field-box");
  box.dataset.field = field;
  box.append(...nodes);
  return box;
}
