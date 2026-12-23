import assert from "node:assert/strict";
import test from "node:test";

import { normalizeForm } from "../js/form-sync.js";
import {
  aliveAtDay, aliveAtNight, allowedCheckNights, checkNights, decisionMoment, emptyForm, heroRole, presenceIssues,
  questionTypes, requiredDays, requiredNights, setIn, suggestTopic, toRequest,
} from "../js/model.js";
import { META, sheriffForm } from "./fixtures.js";

const decision = (period, number, stage) => ({ ...emptyForm(), decision: { period, number, stage } });

test("requiredNights and requiredDays follow the decision moment", () => {
  assert.deepEqual([requiredNights(decision("night", 1, "night")), requiredDays(decision("night", 1, "night"))], [[], []]);
  assert.deepEqual([requiredNights(decision("day", 2, "speeches")), requiredDays(decision("day", 2, "speeches"))], [[1], []]);
  assert.deepEqual([requiredNights(decision("day", 2, "vote")), requiredDays(decision("day", 2, "vote"))], [[1], [2]]);
  assert.deepEqual([requiredNights(decision("night", 3, "night")), requiredDays(decision("night", 3, "night"))], [[1, 2], [2, 3]]);
  assert.deepEqual(requiredNights(emptyForm()), []);
});

test("checkNights stops at the holder's death", () => {
  const base = { ...decision("day", 4, "speeches"), trueRoles: { sheriff: 5, don: 10, mafia: [] } };
  assert.deepEqual(checkNights(base, "sheriff"), [1, 2, 3]);
  const killed = { ...base, nights: [{ night: 2, outcome: "killed", seat: 5 }] };
  assert.deepEqual(checkNights(killed, "sheriff"), [1]);
  const voted = { ...base, days: [{ day: 3, nominations: [], votes: [], eliminated: [{ seat: 10, how: "voted" }] }] };
  assert.deepEqual(checkNights(voted, "don"), [1, 2]);
  assert.deepEqual(checkNights(emptyForm(), "sheriff"), []);
});

test("don checks stop being required after the sheriff is found", () => {
  const base = { ...decision("day", 4, "speeches"), trueRoles: { sheriff: 5, don: 10, mafia: [] } };
  const form = { ...base, donChecks: [{ night: 1, seat: 2 }, { night: 2, seat: 5 }] };
  assert.deepEqual(checkNights(form, "don"), [1, 2]);
  assert.deepEqual(allowedCheckNights(form, "don"), [1, 2, 3]);
  assert.deepEqual(checkNights(form, "sheriff"), [1, 2, 3]);
});

test("aliveAtDay drops killed and eliminated seats of earlier turns", () => {
  const form = {
    ...emptyForm(),
    nights: [{ night: 1, outcome: "killed", seat: 4 }, { night: 2, outcome: "killed", seat: 2 }],
    days: [{ day: 2, nominations: [], votes: [], eliminated: [{ seat: 7, how: "voted" }] }],
  };
  assert.deepEqual(aliveAtDay(form, 2), [1, 2, 3, 5, 6, 7, 8, 9, 10]);
  assert.deepEqual(aliveAtDay(form, 3), [1, 3, 5, 6, 8, 9, 10]);
});

test("presenceIssues lists the empty groups and is silent for a complete form", () => {
  const fields = presenceIssues(emptyForm()).map((i) => i.field);
  for (const field of ["heroSeat", "trueRoles", "topic", "decision", "question", "split"]) {
    assert.ok(fields.includes(field), field);
  }
  assert.deepEqual(presenceIssues(sheriffForm()), []);
});

test("presenceIssues names the missing check group and day data", () => {
  const form = { ...sheriffForm(), sheriffChecks: [], days: sheriffForm().days.map((d) => (d.day === 2 ? { ...d, nominations: [] } : d)) };
  const fields = presenceIssues(form).map((i) => i.field);
  assert.ok(fields.includes("sheriffChecks"));
  assert.ok(fields.includes("days.2.nominations"));
  assert.ok(!fields.includes("donChecks"));
});

test("a night-1 decision needs no day or night data", () => {
  const form = { ...sheriffForm(), decision: { period: "night", number: 1, stage: "night" }, days: [], nights: [], sheriffChecks: [], donChecks: [] };
  const fields = presenceIssues(form).map((i) => i.field);
  assert.deepEqual(fields.filter((f) => /^(days|nights)\./.test(f) || f.endsWith("Checks")), []);
});

test("suggestTopic covers critical round, popil-N, other roles and absence", () => {
  const peaceful = { ...emptyForm(), heroSeat: 3 };
  assert.equal(suggestTopic({ ...peaceful, criticalRound: true }, META), "critical-round");
  const vote = {
    ...peaceful,
    decision: { period: "day", number: 2, stage: "vote" },
    question: { type: "vote", text: "x" },
    days: [{ day: 2, nominations: [{ by: 1, target: 5 }, { by: 2, target: 6 }, { by: 3, target: 7 }, { by: 4, target: 5 }], votes: [], eliminated: [] }],
  };
  assert.equal(suggestTopic(vote, META), "popil-3");
  const mafia = { ...vote, heroSeat: 6, trueRoles: { sheriff: null, don: null, mafia: [6, 7] } };
  assert.equal(suggestTopic(mafia, META), null);
  assert.equal(suggestTopic(emptyForm(), META), null);
});

test("normalizeForm keeps a chosen topic and only fills an empty one", () => {
  const vote = {
    ...emptyForm(), heroSeat: 3, topic: "popil-2",
    decision: { period: "day", number: 2, stage: "vote" }, question: { type: "vote", text: "x" },
    nights: [{ night: 1, outcome: "killed", seat: 4 }],
    days: [{ day: 2, nominations: [{ by: 1, target: 5 }, { by: 2, target: 6 }, { by: 3, target: 7 }], votes: [], eliminated: [] }],
  };
  assert.equal(normalizeForm(vote, META).topic, "popil-2");
  assert.equal(normalizeForm({ ...vote, topic: null }, META).topic, "popil-3");
});

test("normalizeForm prunes blocks after the decision and keeps stored votes", () => {
  const form = { ...sheriffForm(), decision: { period: "day", number: 3, stage: "speeches" } };
  const next = normalizeForm(form, META);
  assert.deepEqual(next.days.map((d) => d.day), [2, 3]);
  assert.deepEqual(next.days[1].votes, []);
  assert.deepEqual(next.nights.map((n) => n.night), [1, 2]);
  assert.deepEqual(next.days[0].votes, form.days[0].votes);
  assert.equal(heroRole(next), "sheriff");
});

test("normalizeForm replaces an unsupported question type", () => {
  const form = { ...sheriffForm(), question: { type: "vote", text: "В кого голосуете?" } };
  const next = normalizeForm(form, META);
  assert.equal(next.question.type, "check");
  assert.equal(next.question.text, "Кого проверяете этой ночью?");
});

test("setIn returns a new object and leaves the input unchanged", () => {
  const form = emptyForm();
  const next = setIn(form, ["trueRoles", "sheriff"], 4);
  assert.notEqual(next, form);
  assert.equal(form.trueRoles.sheriff, null);
  assert.equal(next.trueRoles.sheriff, 4);
  const list = setIn({ a: [1, 2, 3] }, ["a", 1], 9);
  assert.deepEqual(list.a, [1, 9, 3]);
});

test("lifted pair leaves the table after day 1", () => {
  const form = { ...emptyForm(), split: { partner: 5, decidedBy: 10, lifted: true } };
  for (const alive of [aliveAtNight(form, 1), aliveAtDay(form, 2)]) {
    assert.deepEqual(alive, [2, 3, 4, 6, 7, 8, 9, 10]);
  }
  assert.equal(aliveAtDay(form, 1).length, 10);
});

test("only rounds of the chain with votes are sent", () => {
  const cast = [{ target: 10, voters: [1, 2] }];
  const empty = [{ target: 10, voters: [] }];
  const form = {
    ...emptyForm(), decision: { period: "night", number: 2, stage: "night" },
    days: [{ day: 2, nominations: [{ by: 3, target: 10 }], votes: [empty, cast], eliminated: [], liftVoters: null }],
    nights: [{ night: 1, outcome: "killed", seat: 4, bestMove: { seats: [] } }],
  };
  const request = toRequest(form);
  assert.deepEqual(request.days[0].votes, []);
  assert.equal("liftVoters" in request.days[0], false);
  assert.equal(request.nights[0].bestMove, null);
  assert.equal(form.days[0].votes.length, 2);
});

const NOMINEES = [{ by: 1, target: 7 }, { by: 3, target: 8 }, { by: 5, target: 2 }];
const TIE = [{ target: 7, voters: [1, 2, 3] }, { target: 8, voters: [5, 6, 8] }, { target: 2, voters: [7, 9, 10] }];
const voting = (votes, seat = 3) => ({
  ...emptyForm(), heroSeat: seat, question: { type: "vote", text: "x" },
  decision: { period: "day", number: 2, stage: "vote" },
  nights: [{ night: 1, outcome: "killed", seat: 4 }],
  days: [{ day: 2, nominations: NOMINEES, votes, eliminated: [], liftVoters: null }],
});

test("decisionMoment follows the rounds of the decision day", () => {
  const leader = [{ target: 7, voters: [1, 2, 3, 5, 6] }, { target: 8, voters: [7, 8, 9] }, { target: 2, voters: [10] }];
  assert.equal(decisionMoment(voting([])), "vote");
  assert.equal(decisionMoment(voting([TIE])), "revote");
  assert.equal(decisionMoment(voting([TIE, TIE])), "lift");
  assert.equal(decisionMoment(voting([leader])), "closed");
  assert.equal(decisionMoment(emptyForm()), null);
  assert.deepEqual(questionTypes(META, "peaceful", voting([]).decision, "lift"), ["free"]);
});

test("raise-all is suggested at a lift for every hero role", () => {
  for (const [seat, trueRoles] of [
    [3, {}], [3, { sheriff: 3, don: 10, mafia: [] }], [3, { sheriff: 5, don: 3, mafia: [] }],
    [3, { sheriff: 5, don: 10, mafia: [3, 6] }],
  ]) {
    const form = { ...voting([TIE, TIE], seat), trueRoles: { sheriff: null, don: null, mafia: [], ...trueRoles } };
    assert.equal(suggestTopic(form, META), "raise-all");
  }
  assert.equal(suggestTopic(voting([TIE]), META), "popil-3");
});

test("the night of the holder's death allows a check without requiring it", () => {
  const form = {
    ...decision("day", 4, "speeches"), trueRoles: { sheriff: 5, don: 10, mafia: [] },
    nights: [{ night: 2, outcome: "killed", seat: 5 }],
  };
  assert.deepEqual(checkNights(form, "sheriff"), [1]);
  assert.deepEqual(allowedCheckNights(form, "sheriff"), [1, 2]);
  assert.deepEqual(allowedCheckNights(form, "don"), [1, 2, 3]);
});
