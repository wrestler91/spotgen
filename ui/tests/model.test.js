import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import {
  aliveAtDay, aliveAtNight, checkNights, toRequest, emptyForm, heroRole, normalizeForm, presenceIssues,
  requiredDays, requiredNights, setIn, suggestTopic,
} from "../js/model.js";

const META = {
  questionTypes: { "sheriff/night/night": ["check", "free"], "peaceful/day/vote": ["vote", "free"] },
  questionDefaults: { vote: "В кого голосуете?", check: "Кого проверяете этой ночью?", free: "Как сыграете?" },
  topics: [
    { role: "peaceful", slug: "popil-3" }, { role: "peaceful", slug: "popil-2" },
    { role: "peaceful", slug: "critical-round" }, { role: "sheriff", slug: "math-win" },
    { role: "mafia", slug: "shooting" },
  ],
};

const decision = (period, number, stage) => ({ ...emptyForm(), decision: { period, number, stage } });

// Форма из примера examples/sheriff.json в виде, который отдаёт сервер.
function sheriffForm() {
  const example = JSON.parse(readFileSync(new URL("../../examples/sheriff.json", import.meta.url), "utf8"));
  const log = example.situation.publicLog;
  const days = {};
  const nights = {};
  for (const e of log) {
    if (e.type === "killed") nights[e.night] = { night: e.night, outcome: "killed", seat: e.seat };
    const day = e.day > 1 ? (days[e.day] ??= { day: e.day, nominations: [], votes: [], eliminated: [] }) : null;
    if (e.type === "nomination") day.nominations.push({ by: e.by, target: e.target });
    if (e.type === "vote") day.votes.push(e.ballots);
    if (e.type === "eliminated") day.eliminated.push({ seat: e.seat, how: e.how });
  }
  const roles = example.world.trueRoles;
  const seatOf = (role) => roles.find((r) => r.role === role).seat;
  return {
    ...emptyForm(),
    heroSeat: 5,
    trueRoles: { sheriff: seatOf("sheriff"), don: seatOf("don"), mafia: roles.filter((r) => r.role === "mafia").map((r) => r.seat) },
    topic: example.topic,
    decision: example.situation.phase,
    question: example.situation.question,
    split: { partner: 2, decidedBy: 10 },
    days: Object.values(days),
    nights: Object.values(nights),
    sheriffChecks: example.world.sheriffChecks,
    donChecks: example.world.donChecks,
  };
}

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

test("normalizeForm prunes blocks after the decision and syncs ballots to nominees", () => {
  const form = { ...sheriffForm(), decision: { period: "day", number: 3, stage: "speeches" } };
  const next = normalizeForm(form, META);
  assert.deepEqual(next.days.map((d) => d.day), [2, 3]);
  assert.deepEqual(next.days[1].votes, []);
  assert.deepEqual(next.nights.map((n) => n.night), [1, 2]);
  assert.deepEqual(next.days[0].votes[0].map((b) => b.target), [5, 6, 8, 7, 2, 1, 10]);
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

test("rounds without a single voter are not sent", () => {
  const empty = [{ target: 10, voters: [] }, { target: 8, voters: [] }];
  const cast = [{ target: 10, voters: [1, 2] }, { target: 8, voters: [] }];
  const form = { ...emptyForm(), days: [{ day: 2, nominations: [{ by: 3, target: 10 }], votes: [empty, cast], eliminated: [] }] };
  assert.deepEqual(toRequest(form).days[0].votes, [cast]);
  assert.equal(form.days[0].votes.length, 2);
});
