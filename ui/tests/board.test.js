import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { arrowPath, seatPoint } from "../js/board/geometry.js";
import { createStrip } from "../js/board/strip.js";
import { createTable } from "../js/board/table.js";
import { SEATS } from "../js/model.js";
import { fakeElement, find, installDom } from "./fake-dom.js";

const css = readFileSync(new URL("../css/board.css", import.meta.url), "utf8");

test("seat points equal the percentages of board.css", () => {
  for (const n of SEATS) {
    const rule = new RegExp(`\\.seat-${n} \\{ left: ([\\d.]+)%; top: ([\\d.]+)%; \\}`).exec(css);
    const { x, y } = seatPoint(n, 42);
    assert.ok(Math.abs(Number(rule[1]) - x) < 0.01 && Math.abs(Number(rule[2]) - y) < 0.01, `seat ${n}`);
  }
});

test("arrow: nothing for the same seat, a path otherwise", () => {
  assert.deepEqual(arrowPath(4, 4), { shaft: "", head: "" });
  const { shaft, head } = arrowPath(1, 6);
  assert.match(shaft, /^M[\d. ]+Q[\d. ]+$/);
  assert.match(head, /^M[\d. ]+L[\d. ]+L[\d. ]+$/);
  assert.notEqual(arrowPath(1, 6, 1).shaft, shaft);
});

function board(overrides = {}, onSeat = () => {}) {
  const seats = Object.fromEntries(SEATS.map((n) => [n, { caption: "мирный", ...overrides[n] }]));
  return { room: "day", title: "День 2", prompt: "Кто?", centre: [], arrows: [], seats, onSeat };
}

test("table updates seats in place and ignores clicks on unavailable ones", (t) => {
  installDom(t);
  const root = fakeElement("section");
  const clicks = [];
  const update = createTable(root);
  update(board({}, (n) => clicks.push(n)));
  const seat = find(root, "seat-4");
  update(board({ 4: { gone: true, reason: "убит в ночь 1" }, 7: { caption: "мафия", badge: "4 голоса" } }, (n) => clicks.push(n)));

  assert.equal(find(root, "seat-4"), seat);
  assert.equal(seat.getAttribute("aria-label"), "Игрок 4, убит в ночь 1");
  assert.equal(seat.getAttribute("aria-disabled"), "true");
  assert.equal(find(root, "seat-7").getAttribute("aria-label"), "Игрок 7, мафия, 4 голоса");
  seat.fire("click");
  find(root, "seat-7").fire("click");
  assert.deepEqual(clicks, [7]);
});

test("centre button keeps its node and runs the latest handler", (t) => {
  installDom(t);
  const root = fakeElement("section");
  const calls = [];
  const update = createTable(root);
  const withCentre = (value) => ({ ...board(), centre: [{ key: "miss", label: "Промах", onClick: () => calls.push(value) }] });
  update(withCentre(1));
  const node = find(root, "miss");
  update(withCentre(2));
  assert.equal(find(root, "miss"), node);
  node.fire("click");
  assert.deepEqual(calls, [2]);
});

test("strip keeps buttons when gaps change and scrolls only on a new step", (t) => {
  installDom(t);
  const root = fakeElement("nav");
  const picked = [];
  const update = createStrip(root, (id) => picked.push(id));
  const steps = [{ id: "roles", label: "Роли" }, { id: "question", label: "Вопрос" }];
  update(steps, "roles", new Set());
  const button = find(root, "step-question");
  button.offsetLeft = 400;
  root.scrollLeft = 7;
  update(steps, "roles", new Set(["question"]));
  assert.equal(find(root, "step-question"), button);
  assert.equal(root.scrollLeft, 7);
  update(steps, "question", new Set());
  assert.equal(root.scrollLeft, 300);
  assert.equal(button.getAttribute("aria-current"), "step");
  button.fire("click");
  assert.deepEqual(picked, ["question"]);
});

test("the legend names the kinds of links on the table, once each", (t) => {
  installDom(t);
  const root = fakeElement("section");
  const update = createTable(root);
  update({ ...board(), arrows: [{ from: 1, to: 2, kind: "defend" }, { from: 2, to: 1, kind: "accuse" }, { from: 3, to: 2, kind: "defend" }] });
  const legend = root.children.at(-1);
  assert.deepEqual(legend.children.map((li) => li.children[1].textContent), ["защищает", "обвиняет"]);
});
