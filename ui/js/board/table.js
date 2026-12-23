// Стол: узлы создаются один раз и обновляются на месте, чтобы не терялись фокус и переходы.
import { el, svgEl } from "../dom.js";
import { SEATS } from "../model.js";
import { BOARD, format } from "../strings.js";
import { arrowPath } from "./geometry.js";

export const ROLE_ICON = Object.freeze({
  sheriff: "M12 2l2.9 6.6 7.1.7-5.4 4.7 1.6 7L12 17.3 5.8 21l1.6-7L2 9.3l7.1-.7z",
  don: "M2 16c3 1.6 6.4 2.4 10 2.4S19 17.6 22 16c-.9-1.5-2.6-1.9-4-2.1L16.8 6.500c-.2-1.300-1.500-1.800-2.600-1.200L12 6.400 9.800 5.300C8.700 4.700 7.400 5.200 7.200 6.500L6 13.900C4.600 14.100 2.900 14.500 2 16z",
  mafia: "M2 8c3-1.500 6-1.500 8.500-.4 1 .4 2 .4 3 0C16 6.500 19 6.500 22 8c.3 5-2 9-5.500 9-2.200 0-3.300-2.500-4.500-2.500S9.700 17 7.500 17C4 17 1.700 13 2 8zM5.500 11c1 1.500 3 1.700 4.500.8-1-1.500-3-1.900-4.500-.8zM18.500 11c-1.500-1.100-3.500-.7-4.500.8 1.500.9 3.500.7 4.500-.8z",
  peaceful: "M12 3a4.500 4.500 0 1 0 0 9 4.500 4.500 0 0 0 0-9zM3.500 21c.4-4.700 4-7.500 8.500-7.500s8.100 2.800 8.500 7.500z",
});

function setText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

function createSeat(n, onClick) {
  const node = el("button", `seat seat-${n}`);
  node.type = "button";
  node.dataset.key = `seat-${n}`;
  node.addEventListener("click", () => onClick(n));
  const icon = svgEl("svg", { viewBox: "0 0 24 24", "aria-hidden": "true", class: "seat-icon" });
  const path = svgEl("path", { "fill-rule": "evenodd", fill: "currentColor" });
  icon.append(path);
  const caption = el("span", "seat-cap");
  const badge = el("span", "seat-badge");
  const full = el("span", "seat-badge-full");
  const short = el("span", "seat-badge-short");
  badge.append(full, short);
  node.append(el("span", "seat-number", String(n)), caption, icon, badge);
  return { node, icon, path, caption, badge, full, short };
}

const seatClass = (n, seat) => [
  "seat", `seat-${n}`, `seat-card-${seat.card ?? "hidden"}`,
  seat.hero && "is-hero", seat.selected && "is-selected", seat.armed && "is-armed",
  seat.blocked && "is-blocked", seat.gone && "is-gone",
].filter(Boolean).join(" ");

// Всё, что видно на месте и на стрелках, повторено словами в подписи кнопки.
const seatLabel = (n, seat) => [
  format(BOARD.seat, { n }), !seat.gone && seat.caption, seat.badge, seat.reason,
].filter(Boolean).join(", ");

function updateSeat(parts, n, seat, readOnly) {
  const { node, icon, path, caption, badge, full, short } = parts;
  node.className = seatClass(n, seat);
  node.setAttribute("aria-pressed", String(Boolean(seat.selected || seat.armed)));
  node.setAttribute("aria-disabled", String(Boolean(readOnly || seat.blocked || seat.gone)));
  node.setAttribute("aria-label", seatLabel(n, seat));
  setText(caption, seat.caption ?? "");
  icon.classList.toggle("is-hidden", !seat.icon);
  icon.classList.toggle("is-sheriff", seat.icon === "sheriff");
  if (seat.icon) path.setAttribute("d", ROLE_ICON[seat.icon]);
  badge.classList.toggle("is-hidden", !seat.badge);
  setText(full, seat.badge ?? "");
  setText(short, seat.badgeShort ?? seat.badge ?? "");
}

function createCentreButton(item) {
  const node = el("button", item.card ? `centre-btn centre-card centre-card-${item.card}` : "centre-btn");
  node.type = "button";
  node.dataset.key = item.key;
  const label = el("span", "centre-label");
  if (item.card) {
    const icon = svgEl("svg", { viewBox: "0 0 24 24", "aria-hidden": "true", class: "centre-icon" });
    icon.append(svgEl("path", { d: ROLE_ICON[item.card], "fill-rule": "evenodd", fill: "currentColor" }));
    node.append(icon);
  }
  node.append(label);
  return { node, label };
}

// Кнопки в центре переиспользуются по ключу; обработчик всегда берётся из последней доски.
function createCentre(box) {
  const nodes = new Map();
  const actions = new Map();
  let order = "";
  return (items) => {
    for (const item of items) {
      if (!nodes.has(item.key)) {
        const parts = createCentreButton(item);
        parts.node.addEventListener("click", () => actions.get(item.key)?.());
        nodes.set(item.key, parts);
      }
      actions.set(item.key, item.onClick);
      const { node, label } = nodes.get(item.key);
      setText(label, item.label);
      node.setAttribute("aria-pressed", String(Boolean(item.pressed)));
    }
    const next = items.map((i) => i.key).join("|");
    if (next !== order) box.replaceChildren(...items.map((i) => nodes.get(i.key).node));
    box.classList.toggle("has-cards", items.some((i) => i.card));
    order = next;
  };
}

// Номер дуги для каждой стрелки среди стрелок той же пары мест: 0, 1, -1, 2, …
function lanes(arrows) {
  const seen = new Map();
  return arrows.map(({ from, to }) => {
    const pair = `${Math.min(from, to)}-${Math.max(from, to)}`;
    const n = seen.get(pair) ?? 0;
    seen.set(pair, n + 1);
    return n % 2 ? (n + 1) / 2 : -n / 2;
  });
}

function createArrow() {
  const group = svgEl("g", {});
  const shaft = svgEl("path", { class: "arrow-shaft" });
  const head = svgEl("path", {});
  group.append(shaft, head);
  return { group, shaft, head };
}

function createArrows(layer) {
  const nodes = [];
  return (arrows) => {
    while (nodes.length < arrows.length) nodes.push(createArrow());
    if (layer.children.length !== arrows.length) layer.replaceChildren(...nodes.slice(0, arrows.length).map((n) => n.group));
    const lane = lanes(arrows);
    arrows.forEach(({ from, to, kind, strong }, i) => {
      const { shaft, head } = arrowPath(from, to, lane[i]);
      nodes[i].shaft.setAttribute("d", shaft);
      nodes[i].head.setAttribute("d", head);
      nodes[i].group.setAttribute("class", `arrow arrow-${kind}${strong ? " is-strong" : ""}`);
    });
  };
}

// Легенда называет только типы связей, которые сейчас на столе: цвета одного мало.
function createLegend(list) {
  let shown = "";
  return (arrows) => {
    const kinds = [...new Set(arrows.filter((a) => a.from !== a.to).map((a) => a.kind))];
    if (kinds.join() === shown) return;
    shown = kinds.join();
    list.replaceChildren(...kinds.map((kind) => {
      const item = el("li", `arrow-${kind}`);
      item.append(el("span", "legend-mark"), el("span", "legend-text", BOARD.links[kind]));
      return item;
    }));
  };
}

export function createTable(root) {
  let board = null;
  const onSeat = (n) => {
    const seat = board.seats[n];
    if (!seat.blocked && !seat.gone) board.onSeat?.(n);
  };
  const title = el("h2", "table-title");
  const layer = svgEl("svg", { viewBox: "0 0 100 100", "aria-hidden": "true", class: "table-arrows" });
  const seats = new Map(SEATS.map((n) => [n, createSeat(n, onSeat)]));
  const prompt = el("p", "table-prompt");
  prompt.setAttribute("aria-live", "polite");
  const centre = el("div", "table-centre");
  const buttons = el("div", "centre-buttons");
  centre.append(prompt, buttons);
  const legend = el("ul", "legend");
  root.append(title, el("div", "table-rim"), el("div", "table-felt"), layer, el("div", "table-host", BOARD.host),
    ...[...seats.values()].map((s) => s.node), centre, legend);
  const updateCentre = createCentre(buttons);
  const updateArrows = createArrows(layer);
  const updateLegend = createLegend(legend);

  return function update(next) {
    board = next;
    document.body.dataset.room = next.room;
    setText(title, next.title);
    setText(prompt, next.prompt);
    updateCentre(next.centre);
    updateArrows(next.arrows);
    updateLegend(next.arrows);
    for (const [n, parts] of seats) updateSeat(parts, n, next.seats[n], !next.onSeat);
  };
}
