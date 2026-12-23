// Лента этапов: кнопки живут по id этапа, чтобы начатый клик дошёл до своей кнопки.
import { el } from "../dom.js";
import { BOARD } from "../strings.js";

function createStep(id, onPick) {
  const node = el("button", "strip-step");
  node.type = "button";
  node.dataset.key = `step-${id}`;
  node.addEventListener("click", () => onPick(id));
  const label = el("span", "strip-label");
  const gap = el("span", "strip-gap");
  gap.append(el("span", "visually-hidden", BOARD.hasGaps));
  node.append(label, gap);
  return { node, label, gap };
}

// scrollIntoView не годится: он прокручивает и страницу, а нужна только лента.
function centre(root, node) {
  root.scrollLeft = node.offsetLeft - (root.clientWidth - node.offsetWidth) / 2;
}

export function createStrip(root, onPick) {
  const buttons = new Map();
  let order = "";
  let current = null;

  return function update(steps, currentId, gaps) {
    for (const { id, label } of steps) {
      if (!buttons.has(id)) buttons.set(id, createStep(id, onPick));
      const parts = buttons.get(id);
      if (parts.label.textContent !== label) parts.label.textContent = label;
      parts.gap.hidden = !gaps.has(id);
      if (id === currentId) parts.node.setAttribute("aria-current", "step");
      else parts.node.removeAttribute("aria-current");
    }
    const next = steps.map((s) => s.id).join("|");
    if (next !== order) root.replaceChildren(...steps.map((s) => buttons.get(s.id).node));
    order = next;
    if (currentId !== current && buttons.has(currentId)) centre(root, buttons.get(currentId).node);
    current = currentId;
  };
}
