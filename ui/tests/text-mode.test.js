import test from "node:test";
import assert from "node:assert/strict";
import { renderTextMode } from "../js/text-mode.js";
import { fakeElement, find, installDom } from "./fake-dom.js";

test("role and text survive editing each other without a re-render", (t) => {
  installDom(t);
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
