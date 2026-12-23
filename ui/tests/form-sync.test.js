import assert from "node:assert/strict";
import test from "node:test";

import { adoptForm, lostData, normalizeForm, settleForm } from "../js/form-sync.js";
import { aliveAtDay, emptyForm, toRequest } from "../js/model.js";
import { castVote, dayView, writeRound } from "../js/voting.js";
import { EXAMPLES, META, exampleForm, sheriffForm } from "./fixtures.js";

const settle = (form) => settleForm(form, META);
const normalize = (form) => normalizeForm(form, META);
const dayOf = (form, number) => form.days.find((d) => d.day === number);
const withDay = (form, number, changes) => ({
  ...form, days: form.days.map((d) => (d.day === number ? { ...d, ...changes } : d)),
});

// Все живые голосуют против `target`: другой кандидат уходит.
function allAgainst(form, number, target) {
  const day = dayOf(form, number);
  const alive = aliveAtDay(form, number);
  const view = dayView(day, day.nominations.map((n) => n.target), alive, true);
  const round = alive.reduce((ballots, seat) => castVote(ballots, seat, target), view.rounds[0]);
  return withDay(form, number, writeRound(day, view, 0, round));
}

test("examples survive adopt, settle and the request unchanged", () => {
  for (const name of EXAMPLES) {
    const adopted = adoptForm(exampleForm(name), META);
    assert.deepEqual(toRequest(settle(adopted)), exampleForm(name), name);
  }
});

test("settleForm is idempotent", () => {
  for (const name of EXAMPLES) {
    const once = settle(adoptForm(exampleForm(name), META));
    assert.deepEqual(settle(once), once, name);
  }
});

test("changing a day-2 vote and back loses nothing, also when a role holder leaves", () => {
  for (const name of EXAMPLES) {
    const original = settle(adoptForm(exampleForm(name), META));
    const stored = dayOf(original, 2).votes[0];
    for (const { target } of stored) {
      const changed = normalize(allAgainst(original, 2, target));
      const back = normalize(withDay(changed, 2, { votes: dayOf(original, 2).votes }));
      assert.deepEqual(settle(back), original, `${name}: против ${target}`);
    }
  }
});

test("a real change removes the voter and the checks, and lostData names them", () => {
  const original = settle(adoptForm(sheriffForm(), META));
  const sheriff = original.trueRoles.sheriff;
  const nominated = { day: 2, nominations: dayOf(original, 2).nominations };
  assert.ok(nominated.nominations.some((n) => n.target === sheriff));
  const changed = normalize(allAgainst(original, 2, sheriff));
  const next = settle(changed);
  assert.ok(!aliveAtDay(next, 3).includes(sheriff));
  assert.deepEqual(next.sheriffChecks.map((r) => r.night), [1]);
  const lost = lostData(changed, next);
  assert.deepEqual(lost.filter((i) => i.kind === "checks"), [{ kind: "checks", role: "sheriff", number: 2 }]);
  assert.deepEqual(lost.find((i) => i.kind === "voters"), { kind: "voters", number: 3, seats: [sheriff] });
  assert.deepEqual(lostData(original, settle(original)), []);
});

const TIE = [{ target: 7, voters: [1, 2, 3] }, { target: 8, voters: [5, 6, 8] }, { target: 2, voters: [7, 9, 10] }];
const voted = (seat) => ({ seat, how: "voted" });
const tiedDay = (rounds, liftVoters, eliminated) => {
  const base = settle(adoptForm(sheriffForm(), META));
  return withDay(
    { ...base, days: base.days.filter((d) => d.day === 2), decision: { period: "night", number: 2, stage: "night" },
      nights: base.nights.filter((n) => n.night === 1) },
    2, { nominations: [{ by: 1, target: 7 }, { by: 3, target: 8 }, { by: 5, target: 2 }], votes: rounds, liftVoters, eliminated },
  );
};

test("an unfinished chain keeps the stored outcome", () => {
  const stored = [voted(7), voted(8), voted(2)];
  for (const rounds of [[TIE, TIE], [TIE, []]]) {
    const next = settle(normalize(tiedDay(rounds, null, stored)));
    assert.deepEqual(dayOf(next, 2).eliminated, stored);
    assert.deepEqual(dayOf(next, 2).votes, rounds);
  }
});

test("a finished chain replaces the outcome and keeps removals", () => {
  const removed = { seat: 1, how: "removed" };
  const passed = settle(normalize(tiedDay([TIE, TIE], [1, 2, 3, 5, 6], [removed])));
  assert.deepEqual(dayOf(passed, 2).eliminated, [voted(7), voted(8), voted(2), removed]);
  const failed = settle(normalize(tiedDay([TIE, TIE], [1, 2], [voted(7), removed])));
  assert.deepEqual(dayOf(failed, 2).eliminated, [removed]);
});

test("the day-1 lift follows the voters, an imported one without voters stays", () => {
  const form = (split) => settle(normalize({ ...emptyForm(), split: { partner: 5, decidedBy: 10, ...split } })).split;
  assert.equal(form({ voters: [2, 3, 4, 6, 7, 8] }).lifted, true);
  assert.equal(form({ voters: [2], lifted: true }).lifted, false);
  assert.equal(form({ lifted: true }).lifted, true);
  assert.equal("lifted" in form({}), false);
});

test("check results follow the roles", () => {
  const original = settle(adoptForm(sheriffForm(), META));
  const next = settle({ ...original, trueRoles: { ...original.trueRoles, mafia: [2, 7] } });
  assert.equal(next.sheriffChecks.find((r) => r.seat === 2).result, "black");
});

test("a check in the night the holder is killed survives", () => {
  const next = settle(adoptForm(exampleForm("peaceful"), META));
  assert.ok(next.sheriffChecks.some((r) => r.night === 3));
});

test("an old draft with extra candidates in the revote opens without losses", () => {
  const extra = [...TIE.slice(0, 2).map((b) => ({ ...b })), { target: 2, voters: [] }];
  const first = [{ target: 7, voters: [1, 2, 3] }, { target: 8, voters: [5, 6, 8] }, { target: 2, voters: [7, 9] }];
  const draft = tiedDay([first, extra], null, []);
  delete dayOf(draft, 2).liftVoters;
  const adopted = adoptForm(draft, META);
  assert.deepEqual(dayOf(adopted, 2).votes[1], TIE.slice(0, 2));
  assert.equal(dayOf(adopted, 2).liftVoters, null);
});

test("normalizeForm clears the decision day only as far as the stage requires", () => {
  const form = { ...sheriffForm(), decision: { period: "day", number: 3, stage: "speeches" } };
  assert.deepEqual(dayOf(normalize(form), 3).votes, []);
  const voting = dayOf(normalize({ ...form, decision: { period: "day", number: 3, stage: "vote" } }), 3);
  assert.equal(voting.votes.length, 1);
  assert.deepEqual(voting.eliminated, []);
});

test("the lift question takes the lift text and gives it back", () => {
  const base = tiedDay([TIE, TIE], null, []);
  const atLift = normalize({ ...base, decision: { period: "day", number: 2, stage: "vote" }, question: null, days: base.days });
  assert.equal(atLift.question.type, "free");
  assert.equal(atLift.question.text, META.questionDefaults.lift);
  const back = normalize(withDay(atLift, 2, { votes: [] }));
  assert.equal(back.question.text, META.questionDefaults.free);
});

test("moving a role there and back keeps the checks, a real move drops the unlived nights", () => {
  const form = sheriffForm();
  const seat = form.trueRoles.sheriff;
  const move = (f, to) => normalizeForm({ ...f, trueRoles: { ...f.trueRoles, sheriff: to } }, META);
  const killed = form.nights.find((n) => n.night === 1).seat;
  assert.deepEqual(settleForm(move(move(form, killed), seat), META).sheriffChecks, settleForm(form, META).sheriffChecks);
  assert.deepEqual(settleForm(move(form, killed), META).sheriffChecks.filter((r) => r.night > 1), []);
});
