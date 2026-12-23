import test from "node:test";
import assert from "node:assert/strict";
import { renderTextMode } from "../js/text-mode.js";

// Минимальная замена DOM: только то, что использует renderTextMode.
function fakeElement(tag) {
  const listeners = {};
  return {
    tag, children: [], dataset: {}, value: "", textContent: "", className: "",
    classList: { add() {}, toggle() {} },
    append(...nodes) { this.children.push(...nodes); },
    setAttribute() {},
    addEventListener(type, fn) { listeners[type] = fn; },
    fire(type) { listeners[type]?.(); },
  };
}

function find(node, key) {
  if (node?.dataset?.key === key) return node;
  for (const child of node?.children ?? []) {
    const found = find(child, key);
    if (found) return found;
  }
  return null;
}

test("role and text survive editing each other without a re-render", (t) => {
  globalThis.document = { createElement: fakeElement };
  t.after(() => { delete globalThis.document; });
  let draft = { role: "", text: "" };
  const container = fakeElement("div");
  renderTextMode(container, draft, { roles: ["civilian"], maxTextBytes: 100 }, {
    onDraft: (patch) => { draft = { ...draft, ...patch }; },
    onParse() {},
  });
  const role = find(container, "text-role");
  const area = find(container, "text-source");

  role.value = "civilian";
  role.fire("change");
  area.value = "ситуация";
  area.fire("input");
  assert.deepEqual(draft, { role: "civilian", text: "ситуация" });

  role.value = "";
  role.fire("change");
  assert.deepEqual(draft, { role: "", text: "ситуация" });
});
