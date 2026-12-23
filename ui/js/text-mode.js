import { button, el, labelled, select, textArea } from "./dom.js";
import { ROLE_LABEL, TEXT_MODE, UI } from "./strings.js";

const encoder = new TextEncoder();

export function byteLength(text) {
  return encoder.encode(text).length;
}

// draft: {role, text}; onDraft(patch) сохраняет только изменённое поле, onParse() запускает разбор.
export function renderTextMode(container, draft, meta, handlers) {
  const section = el("div", "text-mode");
  section.append(el("p", "block-note", TEXT_MODE.intro));
  const roles = [{ value: "", label: TEXT_MODE.rolePick }, ...meta.roles.map((r) => ({ value: r, label: ROLE_LABEL[r] }))];
  section.append(labelled(TEXT_MODE.role, select(roles, draft.role, (role) => handlers.onDraft({ role }), "text-role"), { required: true }));
  const counter = el("span", "byte-counter", "");
  const area = textArea(draft.text, TEXT_MODE.placeholder, () => {}, "text-source", 10);
  const refresh = () => {
    const used = byteLength(area.value);
    counter.textContent = TEXT_MODE.bytes.replace("{used}", used).replace("{max}", meta.maxTextBytes);
    counter.classList.toggle("is-over", used > meta.maxTextBytes);
  };
  area.addEventListener("input", () => {
    handlers.onDraft({ text: area.value });
    refresh();
  });
  refresh();
  const label = labelled(TEXT_MODE.textLabel, area, { required: true });
  label.append(counter);
  section.append(label);
  const parse = button(UI.actions.parse, handlers.onParse, "btn btn-primary", "text-parse");
  const progress = el("div", "text-progress");
  progress.setAttribute("role", "status");
  section.append(parse, progress);
  container.append(section);
}

export function renderNotices(container, result) {
  container.replaceChildren();
  container.hidden = !result;
  if (!result) return;
  container.append(el("p", "notice-title", TEXT_MODE.done));
  const groups = [[TEXT_MODE.dropped, result.dropped], [TEXT_MODE.inferred, result.inferred], [TEXT_MODE.notes, result.notes]];
  for (const [title, items] of groups) {
    if (!items?.length) continue;
    const list = el("ul", "notice-list");
    list.append(...items.map((text) => el("li", "", text)));
    container.append(el("h4", "notice-heading", title), list);
  }
}
