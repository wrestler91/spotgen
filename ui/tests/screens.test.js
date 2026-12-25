import test from "node:test";
import assert from "node:assert/strict";
import { normalizeForm, settleForm } from "../js/form-sync.js";
import * as ballots from "../js/form/ballots.js";
import * as nominations from "../js/form/nominations.js";
import * as speeches from "../js/form/speeches.js";
import * as night from "../js/form/night.js";
import * as notes from "../js/form/notes.js";
import * as question from "../js/form/question.js";
import * as roles from "../js/form/roles.js";
import { emptyForm, setIn, toRequest } from "../js/model.js";
import { screenFor } from "../js/screens.js";
import { stepsFor } from "../js/steps.js";
import { fakeElement, find, installDom } from "./fake-dom.js";
import { EXAMPLES, META, exampleForm, sheriffForm } from "./fixtures.js";

const META_OVERRIDE = { current: META };

function texts(node) {
  return [node.textContent, ...(node.children ?? []).flatMap(texts)].filter(Boolean);
}

// Мини-копия цикла main.js: форма и состояние экрана живут вне экранов.
const stepTab = (screen, stepId) => (stepId.startsWith("day-")
  ? [[speeches, "speeches"], [ballots, "votes"], [nominations, "nominations"]].find(([m]) => m === screen)?.[1] ?? "split"
  : null);

function harness(screen, stepId, form, ui = {}) {
  const state = { form, ui: { rolesOpen: true, armed: null, mode: null, night: null, refused: false, ...ui } };
  const ctx = () => ({
    form: state.form, ui: state.ui, meta: META_OVERRIDE.current, tab: stepTab(screen, stepId),
    step: stepsFor(state.form).find((s) => s.id === stepId),
    setForm: (next) => { state.form = normalizeForm(typeof next === "function" ? next(state.form) : next, META); },
    setText: (path, value) => { state.form = setIn(state.form, path, value); },
    setUi: (changes) => { state.ui = { ...state.ui, ...changes }; },
  });
  const panel = () => {
    const root = fakeElement("div");
    screen.panel(root, ctx());
    return root;
  };
  const click = (seat) => {
    const board = screen.board(ctx());
    if (!board.seats[seat].blocked && !board.seats[seat].gone) board.onSeat(seat);
  };
  return { state, panel, click, board: () => screen.board(ctx()) };
}

const decisionNight = (form, number) => ({ ...form, decision: { period: "night", number, stage: "night" } });
const blocked = (view) => Object.entries(view.board().seats).filter(([, s]) => s.blocked).map(([n]) => Number(n));

test("a taken role moves to the new seat, a third mafia is refused", () => {
  const trueRoles = { sheriff: 2, don: 3, mafia: [4, 5] };
  assert.deepEqual(roles.assignRole(trueRoles, 7, "sheriff"), { sheriff: 7, don: 3, mafia: [4, 5] });
  assert.deepEqual(roles.assignRole(trueRoles, 4, "don"), { sheriff: 2, don: 4, mafia: [5] });
  assert.deepEqual(roles.assignRole(trueRoles, 3, "peaceful"), { sheriff: 2, don: null, mafia: [4, 5] });
  assert.equal(roles.assignRole(trueRoles, 7, "mafia"), null);
});

test("a peaceful hero gets no night moment", (t) => {
  installDom(t);
  const form = { ...emptyForm(), heroSeat: 1, trueRoles: { sheriff: 2, don: 3, mafia: [4, 5] } };
  assert.equal(find(harness(question, "question", form).panel(), "decision-period-night"), null);
  const sheriff = harness(question, "question", { ...form, heroSeat: 2 });
  assert.ok(find(sheriff.panel(), "decision-period-night"));
});

test("checks block the holder and earlier targets, not the night victim", () => {
  const form = decisionNight(sheriffForm(), 3);
  const { sheriff, don } = form.trueRoles;
  const victim = form.nights[0].seat;
  const first = form.sheriffChecks.find((r) => r.night === 1).seat;
  assert.ok(night.blockedForCheck(form, "sheriff", 2).has(sheriff));
  assert.ok(night.blockedForCheck(form, "sheriff", 2).has(first));
  assert.ok(!night.blockedForCheck(form, "sheriff", 1).has(victim));
  assert.ok(!night.blockedForCheck(form, "don", 1).has(victim));
  assert.ok(night.blockedForCheck(form, "don", 1).has(don));
});

test("no miss on night 1", () => {
  const form = decisionNight(sheriffForm(), 3);
  assert.deepEqual(harness(night, "night-1", form).board().centre, []);
  assert.equal(harness(night, "night-2", form).board().centre[0].key, "miss");
});

test("best move takes three seats and only one night of the game", () => {
  let form = decisionNight(sheriffForm(), 3);
  form = { ...form, nights: form.nights.map((n) => ({ ...n, bestMove: null })) };
  const view = harness(night, "night-1", form, { mode: "best" });
  const free = [1, 2, 3, 5, 6, 7, 8, 9, 10].filter((s) => s !== form.nights[0].seat);
  for (const seat of free.slice(0, 4)) view.click(seat);
  assert.equal(view.state.form.nights[0].bestMove.seats.length, 3);
  const second = harness(night, "night-2", view.state.form, { mode: "best" }).board();
  assert.equal(second.onSeat, null);
});

test("check row in the night of the holder's death is optional", (t) => {
  installDom(t);
  const base = decisionNight(sheriffForm(), 3);
  const form = { ...base, nights: base.nights.map((n) => (n.night === 2 ? { ...n, seat: base.trueRoles.sheriff } : n)), sheriffChecks: [] };
  const view = harness(night, "night-2", form, { mode: "sheriff" });
  assert.ok(find(view.panel(), "night-row-sheriff").children.some((c) => c.textContent === "в ночь гибели — необязательно"));
  assert.ok(view.board().onSeat);
});

test("decision night asks the mafia for the agreement and nothing of the sheriff", (t) => {
  installDom(t);
  const mafia = { ...decisionNight(exampleForm("mafia"), 2), agreement: [] };
  assert.ok(find(harness(night, "night-2", mafia).panel(), "night-row-agreement"));
  const sheriff = harness(night, "night-2", decisionNight(sheriffForm(), 2));
  assert.equal(find(sheriff.panel(), "night-row-agreement"), null);
  assert.equal(sheriff.board().onSeat, null);
});

test("fouls cycle: three for a seated player, four only for a removed one", () => {
  const cycle = (form, times) => Array.from({ length: times }).reduce((f) => notes.addFoul(f, 3), form);
  const seated = { ...emptyForm(), days: [] };
  assert.equal(cycle(seated, 3).fouls[3], 3);
  assert.equal(cycle(seated, 4).fouls[3], undefined);
  const removed = { ...seated, days: [{ day: 2, eliminated: [{ seat: 3, how: "removed" }] }] };
  assert.equal(cycle(removed, 4).fouls[3], 4);
  assert.equal(cycle(removed, 5).fouls[3], undefined);
});

test("two handlers of one rendered panel keep both changes", (t) => {
  installDom(t);
  const view = harness(question, "question", sheriffForm());
  const root = view.panel();
  find(root, "decision-period-day").fire("click");
  find(root, "critical-round").fire("change");
  assert.equal(view.state.form.decision.period, "day");
});

test("a typed hint survives a seat click of the same screen", (t) => {
  installDom(t);
  const view = harness(question, "question", { ...sheriffForm(), criticalRound: null });
  const area = find(view.panel(), "question-hint");
  area.value = "за столом тишина";
  area.fire("input");
  view.click(6);
  assert.equal(view.state.form.question.hint, "за столом тишина");
});

// --- дни ---------------------------------------------------------------------------------

const dayForm = (nominations, extra = {}) => normalizeForm({
  ...sheriffForm(), decision: { period: "night", number: 2, stage: "night" }, speechTags: [],
  nights: [{ night: 1, outcome: "killed", seat: 4 }],
  days: [{ day: 2, nominations: nominations.map(([by, target]) => ({ by, target })), votes: [], eliminated: [], liftVoters: null }],
  ...extra,
}, META);
const dayView2 = (screen, form, ui) => harness(screen, "day-2", form, ui);
const dayOf2 = (view) => view.state.form.days[0];
const NINE = [1, 2, 3, 5, 6, 7, 8, 9, 10];  // за столом в день 2: 4-й убит
const THREE_WAY = [[1, 7], [2, 8], [3, 9]];
const vote = (view, target, voters) => {
  view.state.ui = { ...view.state.ui, armed: target, mode: view.state.ui.mode };
  for (const voter of voters) view.click(voter);
};

test("a second nomination of one player replaces the first, in place", () => {
  const list = [{ by: 1, target: 7 }, { by: 2, target: 8 }];
  assert.deepEqual(nominations.putNomination(list, 1, 9), [{ by: 1, target: 9 }, { by: 2, target: 8 }]);
  const view = dayView2(nominations, dayForm([[1, 7]]));
  view.click(1);
  view.click(9);
  assert.deepEqual(dayOf2(view).nominations, [{ by: 1, target: 9 }]);
});

test("tag arguments: none at once, one seat, a list of four, a day-1 tag", (t) => {
  installDom(t);
  const meta = { ...META, tags: [...META.tags, { id: "sees", args: "list", text: "Видит чёрными {list}" }] };
  META_OVERRIDE.current = meta;
  t.after(() => { META_OVERRIDE.current = META; });
  const view = harness(speeches, "day-1", { ...dayForm([]), speechTags: [] });
  view.click(3);
  find(view.panel(), "tag-vague").fire("click");
  find(view.panel(), "tag-accuses").fire("click");
  view.click(8);
  find(view.panel(), "tag-sees").fire("click");
  for (const seat of [5, 6, 7, 9]) view.click(seat);
  view.board().centre[0].onClick();
  assert.deepEqual(view.state.form.speechTags, [
    { day: 1, speaker: 3, tag: "vague" }, { day: 1, speaker: 3, tag: "accuses", args: [8] },
    { day: 1, speaker: 3, tag: "sees", args: [5, 6, 7, 9] },
  ]);
});

test("a tag of an out player is reported, not deleted", (t) => {
  installDom(t);
  // 1-й поднят в день 1: в день 2 его за столом нет
  const form = { ...dayForm([]), split: { partner: 6, decidedBy: 1, lifted: true }, speechTags: [{ day: 2, speaker: 1, tag: "vague" }] };
  const root = harness(speeches, "day-2", form).panel();
  assert.ok(texts(root).includes("игрок выбыл"));
  assert.equal(form.speechTags.length, 1);
});

test("«Остальные против N» completes a round, the revote offers only the tied", () => {
  const view = dayView2(ballots, dayForm(THREE_WAY), { mode: 0 });
  vote(view, 7, [1, 2, 3]);
  vote(view, 8, [5, 6, 7]);
  view.state.ui.armed = 9;
  view.board().centre.find((c) => c.key === "rest").onClick();
  assert.deepEqual(dayOf2(view).votes[0].map((b) => b.voters), [[1, 2, 3], [5, 6, 7], [8, 9, 10]]);
  view.state.ui = { ...view.state.ui, mode: 1, armed: null };
  assert.deepEqual(NINE.filter((s) => !view.board().seats[s].blocked), [7, 8, 9]);
});

test("lift: «Никто» writes an empty list; a tie of the whole table offers nothing", (t) => {
  installDom(t);
  const tie = [[{ target: 7, voters: [1, 2, 3] }, { target: 8, voters: [5, 6, 7] }, { target: 9, voters: [8, 9, 10] }]];
  const form = dayForm(THREE_WAY);
  const lifted = { ...form, days: [{ ...form.days[0], votes: [tie[0], tie[0]] }] };
  const view = dayView2(ballots, lifted);
  view.board().centre.find((c) => c.key === "lift-none").onClick();
  assert.deepEqual(dayOf2(view).liftVoters, []);
  const all = NINE.map((s) => [s, s]);
  const round = NINE.map((s, i) => ({ target: s, voters: [NINE[(i + 1) % NINE.length]] }));
  const whole = dayForm(all);
  const root = dayView2(ballots, { ...whole, days: [{ ...whole.days[0], votes: [round, round] }] }).panel();
  assert.ok(texts(root).includes("Поделил весь стол: все остаются."));
  assert.equal(find(root, "part-lift"), null);
});

test("removal by the host adds a living seat that is not leaving by vote", () => {
  const form = dayForm([[1, 7]]);
  const played = { ...form, days: [{ ...form.days[0], votes: [[{ target: 7, voters: NINE }]] }] };
  const view = dayView2(ballots, played, { mode: "remove" });
  assert.ok(view.board().seats[7].blocked);
  view.click(9);
  assert.deepEqual(dayOf2(view).eliminated, [{ seat: 9, how: "removed" }]);
});

test("decision day panels name the moment", (t) => {
  installDom(t);
  const base = { ...sheriffForm(), decision: { period: "day", number: 2, stage: "vote" }, speechTags: [] };
  const tie = [{ target: 7, voters: [1, 2, 3] }, { target: 8, voters: [5, 6, 7] }, { target: 9, voters: [8, 9, 10] }];
  const panelFor = (votes) => {
    const form = dayForm(THREE_WAY, { decision: base.decision });
    return texts(dayView2(ballots, { ...form, days: [{ ...form.days[0], votes }] }).panel());
  };
  assert.ok(panelFor([]).includes("Герой решает на первом голосовании."));
  assert.ok(panelFor([tie]).includes("Герой решает на переголосовании."));
  assert.ok(panelFor([tie, tie]).includes("Герой решает на подъёме."));
  assert.ok(panelFor([[{ target: 7, voters: NINE }, { target: 8, voters: [] }, { target: 9, voters: [] }]])
    .includes("День уже решён голосованием: решать нечего."));
});

test("an unconfirmed and a not yet applied outcome have their texts", () => {
  const day = { eliminated: [{ seat: 7, how: "voted" }] };
  const open = { chain: { step: "round", out: [] } };
  assert.match(ballots.outcomeText(open, day), /не подтверждён голосами/);
  const done = { chain: { step: "done", out: [8], reason: "leader" } };
  assert.match(ballots.outcomeText(done, day), /применится/);
  assert.doesNotMatch(ballots.outcomeText({ chain: { ...done.chain, out: [7] } }, day), /применится/);
});

// Тело запроса; «о подъёме не спрашивали» (null) равно отсутствию ключа.
function sent(form) {
  const request = toRequest(settleForm(form, META));
  const days = request.days.map((day) => (day.liftVoters === null
    ? Object.fromEntries(Object.entries(day).filter(([key]) => key !== "liftVoters")) : day));
  return { ...request, days };
}

test("every screen of the examples leaves the request unchanged", (t) => {
  installDom(t);
  for (const name of EXAMPLES) {
    const form = exampleForm(name);
    for (const step of stepsFor(form)) {
      for (const tab of step.tabs.length ? step.tabs : [null]) {
        const view = harness(screenFor(step, tab), step.id, form);
        view.board();
        view.panel();
        assert.deepEqual(sent(view.state.form), form, `${name} ${step.id} ${tab}`);
      }
    }
  }
});

// --- вид ролей и типы связей -----------------------------------------------------------

test("a seat stays neutral until its role is known", () => {
  const view = harness(roles, "roles", emptyForm());
  assert.equal(view.board().seats[3].card, "hidden");
  view.click(3);
  view.board().centre.find((c) => c.key === "card-don").onClick();
  const { seats } = view.board();
  assert.deepEqual([seats[3].card, seats[3].icon, seats[3].caption], ["black", "don", "дон"]);
  assert.equal(seats[4].card, "hidden");
  const full = harness(roles, "roles", sheriffForm()).board().seats;
  assert.ok(Object.values(full).every((s) => s.card !== "hidden"));
});

test("speech links of the whole day are coloured by kind, the speaker's stand out", () => {
  const form = { ...dayForm([]), speechTags: [
    { day: 2, speaker: 1, tag: "accuses", args: [7] }, { day: 2, speaker: 2, tag: "defends", args: [8] },
    { day: 2, speaker: 3, tag: "vote_intent", args: [9] }, { day: 2, speaker: 3, tag: "vague" },
  ] };
  const { arrows } = dayView2(speeches, form, { armed: 2 }).board();
  assert.deepEqual(arrows.map((a) => [a.from, a.to, a.kind, a.strong]),
    [[1, 7, "accuse", false], [2, 8, "defend", true], [3, 9, "intent", false]]);
});

test("nomination, vote and night kill name their links", () => {
  const kinds = (view) => [...new Set(view.board().arrows.map((a) => a.kind))];
  assert.deepEqual(kinds(dayView2(nominations, dayForm([[1, 7]]))), ["nom"]);
  const voted = dayForm([[1, 7]]);
  const played = { ...voted, days: [{ ...voted.days[0], votes: [[{ target: 7, voters: [2] }]] }] };
  assert.deepEqual(kinds(dayView2(ballots, played)), ["vote"]);
  const form = dayForm([]);
  const shot = harness(night, "night-1", form, { mode: "kill" }).board().arrows;
  assert.deepEqual(shot, [{ from: form.trueRoles.don, to: 4, kind: "kill", strong: true }]);
});

test("any seat that left the game can still be checked", (t) => {
  installDom(t);
  const form = decisionNight(sheriffForm(), 3);
  const victim = form.nights[0].seat;
  const cleared = { ...form, sheriffChecks: form.sheriffChecks.filter((r) => r.night !== 2) };
  const view = harness(night, "night-2", cleared, { mode: "sheriff" });
  assert.equal(view.board().seats[victim].gone, false);
  assert.equal(view.board().seats[victim].blocked, false);
});

test("the night victim speaks the next day but neither nominates nor is reported", (t) => {
  installDom(t);
  const form = { ...dayForm([]), speechTags: [{ day: 2, speaker: 4, tag: "vague" }] };
  const speech = harness(speeches, "day-2", form);
  assert.equal(speech.board().seats[4].gone, false);
  assert.ok(!texts(speech.panel()).includes("игрок выбыл"));
  assert.equal(harness(nominations, "day-2", form).board().seats[4].gone, true);
});

test("two seats close a pair tag", (t) => {
  installDom(t);
  const meta = { ...META, tags: [...META.tags, { id: "black_between", args: "pair", text: "Между {list}" }] };
  META_OVERRIDE.current = meta;
  t.after(() => { META_OVERRIDE.current = META; });
  const view = harness(speeches, "day-1", { ...dayForm([]), speechTags: [] });
  view.click(3);
  find(view.panel(), "tag-black_between").fire("click");
  view.click(8);
  view.click(5);
  assert.deepEqual(view.state.form.speechTags, [{ day: 1, speaker: 3, tag: "black_between", args: [5, 8] }]);
  assert.ok(texts(view.panel()).includes("Между 5 и 8"));
});

test("nominated seats are listed above the nominations", (t) => {
  installDom(t);
  const form = dayForm([]);
  const day = { ...form.days[0], nominations: [{ by: 1, target: 9 }, { by: 2, target: 3 }] };
  const root = harness(nominations, "day-2", { ...form, days: [day] }).panel();
  assert.ok(texts(root).includes("Выставлены: 9, 3"));
});

test("day 1 offers no check or vote-intent tags", (t) => {
  installDom(t);
  const extra = ["check_red", "check_black", "vote_intent"].map((id) => ({ id, args: "seat", text: `${id} {seat}` }));
  META_OVERRIDE.current = { ...META, tags: [...META.tags.filter((tag) => !extra.some((e) => e.id === tag.id)), ...extra] };
  t.after(() => { META_OVERRIDE.current = META; });
  const form = { ...dayForm([]), speechTags: [] };
  for (const { id } of extra) {
    assert.equal(find(harness(speeches, "day-1", form).panel(), `tag-${id}`), null);
    assert.ok(find(harness(speeches, "day-2", form).panel(), `tag-${id}`));
  }
});
