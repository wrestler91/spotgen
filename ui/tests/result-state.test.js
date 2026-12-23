import test from "node:test";
import assert from "node:assert/strict";
import { adoptForm } from "../js/form-sync.js";
import { toRequest } from "../js/model.js";
import { fingerprint, resultState } from "../js/result-state.js";
import { META, sheriffForm } from "./fixtures.js";

const ANSWER = { options: [] };
const RUN = "/runs/1";
const state = (job = null, extra = {}) => ({ job, analysis: null, feedback: { ask: null, outcome: null }, runDir: null, ...extra });
const answered = (job = null, extra = {}) => state(job, { analysis: ANSWER, runDir: RUN, ...extra });
const job = (kind, status, issues = []) => ({ id: "j", kind, status, issues, total: 8, done: 0 });
const ERROR = [{ code: "FLAT_GRADES", message: "x" }];
const stored = { runDir: RUN, fingerprint: "f" };

test("no job, running and failed analysis", () => {
  assert.equal(resultState(state()).kind, "hidden");
  assert.equal(resultState(state(job("analyze", "running"))).kind, "loading");
  const bare = resultState(state(job("analyze", "error", ERROR)));
  assert.deepEqual([bare.kind, bare.answer, bare.issues], ["error", null, ERROR]);
  const older = resultState(answered(job("analyze", "error", ERROR)));
  assert.deepEqual([older.kind, older.answer], ["error", ANSWER]);
  assert.equal(resultState(answered(job("analyze", "done"))).kind, "ready");
});

test("a parse never changes the tab; a failed analysis survives it in page memory", () => {
  for (const status of ["running", "error"]) {
    assert.equal(resultState(state(job("normalize", status, ERROR))).kind, "hidden");
    assert.equal(resultState(answered(job("normalize", status, ERROR))).kind, "ready");
  }
  assert.equal(resultState(state(job("normalize", "done")), { failure: ERROR }).kind, "error");
});

test("feedback keeps the answer and exposes its progress or error", () => {
  for (const status of ["running", "error"]) {
    const data = resultState(answered(job("feedback", status, ERROR)));
    assert.deepEqual([data.kind, data.job.status], ["ready", status]);
  }
  for (const outcome of ["saved", "skipped"]) {
    const data = resultState(state(null, { feedback: { ask: null, outcome: { outcome } } }));
    assert.deepEqual([data.kind, data.answer], ["ready", null]);
  }
});

test("origin: current, changed, unknown", () => {
  const origin = (options) => resultState(answered(), options).origin;
  assert.equal(origin({ stored, current: "f" }), "current");
  assert.equal(origin({ stored, current: "g" }), "changed");
  assert.equal(origin({ stored: { ...stored, runDir: "/runs/2" }, current: "f" }), "unknown");
  assert.equal(origin({ current: "f" }), "unknown");
});

test("the fingerprint ignores key order and survives adoptForm", () => {
  assert.equal(fingerprint({ a: 1, b: { c: 2, d: [3] } }), fingerprint({ b: { d: [3], c: 2 }, a: 1 }));
  const form = sheriffForm();
  assert.equal(fingerprint(toRequest(adoptForm(form, META))), fingerprint(toRequest(adoptForm(adoptForm(form, META), META))));
});
