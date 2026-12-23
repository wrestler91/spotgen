import test from "node:test";
import assert from "node:assert/strict";
import { emptyForm } from "../js/model.js";
import { parseHash, stepForField, stepsFor, stepsWithGaps, toHash } from "../js/steps.js";
import { EXAMPLES, exampleForm } from "./fixtures.js";

const at = (period, number, stage = "night") => ({ ...emptyForm(), decision: { period, number, stage } });
const ids = (form) => stepsFor(form).map((s) => s.id);
const tabsOf = (form, id) => stepsFor(form).find((s) => s.id === id).tabs;

test("day decision: finished days vote, the decision day only at the vote stage", () => {
  const speeches = at("day", 3, "speeches");
  assert.deepEqual(ids(speeches), ["roles", "question", "day-1", "night-1", "day-2", "night-2", "day-3", "notes"]);
  assert.deepEqual(tabsOf(speeches, "day-2"), ["nominations", "speeches", "votes"]);
  assert.deepEqual(tabsOf(speeches, "day-3"), ["nominations", "speeches"]);
  assert.deepEqual(tabsOf(at("day", 3, "vote"), "day-3"), ["nominations", "speeches", "votes"]);
});

test("night decision ends with its own step", () => {
  for (const name of ["sheriff", "mafia", "don"]) {
    const form = { ...exampleForm(name), decision: { period: "night", number: 2, stage: "night" } };
    assert.deepEqual(ids(form), ["roles", "question", "day-1", "night-1", "day-2", "night-2", "notes"]);
    assert.equal(stepsFor(form).at(-2).kind, "decision-night");
  }
  assert.deepEqual(ids(at("night", 1)), ["roles", "question", "day-1", "night-1", "notes"]);
  assert.deepEqual(ids(emptyForm()), ["roles", "question", "day-1", "notes"]);
});

test("hash round trip and fallback", () => {
  const form = at("day", 3, "vote");
  assert.equal(toHash("day-3", "votes"), "#day-3/votes");
  assert.deepEqual(parseHash("#day-3/votes", form), { step: "day-3", tab: "votes" });
  assert.deepEqual(parseHash("#day-3/nonsense", form), { step: "day-3", tab: "nominations" });
  assert.deepEqual(parseHash("#day-9", form), { step: "roles", tab: null });
  assert.deepEqual(parseHash("", form), { step: "roles", tab: null });
});

test("every field of the server check has its step", () => {
  const form = at("day", 3, "vote");
  const expected = {
    heroSeat: ["roles", null], trueRoles: ["roles", null], expectedRole: ["roles", null],
    decision: ["question", null], question: ["question", null], topic: ["question", null],
    criticalRound: ["question", null], split: ["day-1", "split"], "days.1.speeches": ["day-1", "speeches"],
    "days.2.nominations": ["day-2", "nominations"], "days.2.speeches": ["day-2", "speeches"],
    "days.2.votes": ["day-2", "votes"], "days.2.lift": ["day-2", "votes"],
    "days.2.eliminated": ["day-2", "votes"], "days.2": ["day-2", "nominations"],
    "nights.2": ["night-2", null], sheriffChecks: ["night-1", null], donChecks: ["night-1", null],
    agreement: ["notes", null], tableFacts: ["notes", null], fouls: ["notes", null],
  };
  for (const [field, [step, tab]] of Object.entries(expected)) {
    assert.deepEqual(stepForField(field, form), { step, tab }, field);
  }
  for (const field of ["form", "unknown", "speechTags", "days.9.votes", "nights.3"]) {
    assert.equal(stepForField(field, form), null, field);
  }
});

test("checks open the first night without a row, agreement the decision night", () => {
  const form = { ...at("night", 3), trueRoles: { sheriff: 5, don: 6, mafia: [7, 8] } };
  form.sheriffChecks = [{ night: 1, seat: 2, result: "red" }];
  assert.equal(stepForField("sheriffChecks", form).step, "night-2");
  assert.equal(stepForField("agreement", form).step, "night-3");
});

test("an empty form marks its steps, the examples have no gaps", () => {
  assert.deepEqual([...stepsWithGaps(emptyForm())].sort(), ["day-1", "question", "roles"]);
  for (const name of EXAMPLES) {
    assert.deepEqual([...stepsWithGaps(exampleForm(name))], [], name);
  }
});

test("the result step appears only with a result", () => {
  const form = at("day", 2, "speeches");
  assert.ok(!ids(form).includes("result"));
  assert.equal(stepsFor(form, true).at(-1).id, "result");
  assert.deepEqual(parseHash("#result", form, true), { step: "result", tab: null });
  assert.deepEqual(parseHash("#result", form), { step: "roles", tab: null });
});
