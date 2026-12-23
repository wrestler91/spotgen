// Всё, что меняет форму ради согласованности. normalizeForm — после каждого изменения, ничего
// не удаляет из-за состава стола; settleForm — единственное место, где итог одного блока
// применяется к остальным.
import {
  CHECK_ROLES, SEATS, allowedCheckNights, aliveAtDay, checkResult, decisionMoment, emptyForm, heroRole, nominees,
  questionTypes, requiredNights, suggestTopic, topicsFor, visibleDays,
} from "./model.js";
import { dayView, isCast, leaders, votesNeeded } from "./voting.js";

const blankDay = (day) => ({ day, nominations: [], votes: [], eliminated: [], liftVoters: null });
const blankNight = (night) => ({ night, outcome: null, seat: null });
const entry = (items, key, number) => (items ?? []).find((item) => item[key] === number);
const sameSeats = (a, b) => a.length === b.length && a.every((seat) => b.includes(seat));

// --- после каждого изменения -----------------------------------------------------------

function decisionDay(day, stage) {
  if (stage !== "vote") return { ...day, votes: [], eliminated: [], liftVoters: null };
  return { ...day, eliminated: [], liftVoters: null };
}

function syncBlocks(form) {
  const days = visibleDays(form).map((d) => {
    const day = entry(form.days, "day", d.day) ?? blankDay(d.day);
    return d.full ? day : decisionDay(day, form.decision.stage);
  });
  const nights = requiredNights(form).map((n) => entry(form.nights, "night", n) ?? blankNight(n));
  return { ...form, days, nights };
}

function syncQuestion(form, meta) {
  const moment = decisionMoment(form);
  const allowed = questionTypes(meta, heroRole(form), form.decision, moment);
  if (allowed.length === 0) {
    return form;
  }
  const defaults = meta.questionDefaults;
  const textFor = (type) => (moment === "lift" ? defaults.lift : defaults[type]);
  const question = form.question;
  if (!question) {
    return { ...form, question: { type: allowed[0], text: textFor(allowed[0]) } };
  }
  const type = allowed.includes(question.type) ? question.type : allowed[0];
  const untouched = !question.text || Object.values(defaults).includes(question.text);
  const momentChanged = moment === "lift" ? question.text !== defaults.lift : question.text === defaults.lift;
  if (type === question.type && !(untouched && momentChanged)) {
    return form;
  }
  return { ...form, question: { ...question, type, text: untouched ? textFor(type) : question.text } };
}

function syncTopic(form, meta) {
  const slugs = new Set(topicsFor(meta, heroRole(form)).map((t) => t.slug));
  const valid = form.topic && slugs.has(form.topic) ? form.topic : null;
  return { ...form, topic: valid ?? suggestTopic(form, meta) };
}

export function normalizeForm(form, meta) {
  return syncTopic(syncQuestion(syncBlocks(form), meta), meta);
}

// --- применение итогов -----------------------------------------------------------------

function settleSplit(split) {
  // у разобранного текста пара может быть поднята без названных голосов
  if (!split?.partner || !split.voters) return split;
  const lifted = split.voters.length >= votesNeeded(SEATS.length);
  return lifted === Boolean(split.lifted) ? split : { ...split, lifted };
}

function withoutOut(day, alive) {
  const seated = (voters) => voters.filter((v) => alive.includes(v));
  return {
    ...day,
    votes: day.votes.map((round) => round.map((b) => ({ ...b, voters: seated(b.voters) }))),
    ...(day.liftVoters ? { liftVoters: seated(day.liftVoters) } : {}),
  };
}

function settledOutcome(day, out) {
  const voted = day.eliminated.filter((e) => e.how === "voted").map((e) => e.seat);
  if (sameSeats(voted, out)) return day.eliminated;
  const removed = day.eliminated.filter((e) => e.how !== "voted");
  return [...out.map((seat) => ({ seat, how: "voted" })), ...removed];
}

function settleDay(form, day, finished) {
  const alive = aliveAtDay(form, day.day);
  const seated = withoutOut(day, alive);
  if (!finished) return seated;
  const view = dayView(seated, nominees(seated), alive, true);
  if (view.chain.step !== "done") return seated;
  const unusedLift = view.lift === undefined && seated.liftVoters;
  return {
    ...seated,
    votes: view.rounds,
    ...(unusedLift ? { liftVoters: null } : {}),
    eliminated: settledOutcome(seated, view.chain.out),
  };
}

function settleChecks(form) {
  if (!form.decision) return form;
  const next = { ...form };
  for (const role of CHECK_ROLES) {
    const holder = form.trueRoles?.[role];
    const allowed = new Set(allowedCheckNights(form, role));
    const known = holder !== null && holder !== undefined;
    next[`${role}Checks`] = (form[`${role}Checks`] ?? [])
      .filter((row) => !known || allowed.has(row.night))
      .map((row) => {
        const result = row.seat === null ? null : checkResult(form, role, row.seat);
        return result && result !== row.result ? { ...row, result } : row;
      });
  }
  return next;
}

export function settleForm(form, meta) {
  let next = { ...form, split: settleSplit(form.split) };
  const finished = new Set(visibleDays(next).filter((d) => d.full).map((d) => d.day));
  for (const number of [...next.days].map((d) => d.day).sort((a, b) => a - b)) {
    // живые позднего дня считаются по уже применённым итогам ранних
    const days = next.days.map((d) => (d.day === number ? settleDay(next, d, finished.has(number)) : d));
    next = { ...next, days };
  }
  return normalizeForm(settleChecks(next), meta);
}

// --- что убрано ------------------------------------------------------------------------

function lostVotes(before, after) {
  const lost = [];
  const gone = new Set();
  const rounds = [];
  before.votes.forEach((round, i) => {
    if (!isCast(round)) return;
    const kept = after.votes[i];
    if (!kept || !sameSeats(round.map((b) => b.target), kept.map((b) => b.target))) {
      rounds.push(i + 1);
      return;
    }
    const voters = new Set(kept.flatMap((b) => b.voters));
    round.flatMap((b) => b.voters).filter((v) => !voters.has(v)).forEach((v) => gone.add(v));
  });
  if (before.liftVoters?.length) {
    if (!after.liftVoters) lost.push({ kind: "lift", number: before.day });
    else before.liftVoters.filter((v) => !after.liftVoters.includes(v)).forEach((v) => gone.add(v));
  }
  if (rounds.length) lost.push({ kind: "rounds", number: before.day, seats: rounds });
  if (gone.size) lost.push({ kind: "voters", number: before.day, seats: [...gone].sort((a, b) => a - b) });
  return lost;
}

export function lostData(before, after) {
  const lost = before.days.flatMap((day) => lostVotes(day, entry(after.days, "day", day.day) ?? blankDay(day.day)));
  for (const role of CHECK_ROLES) {
    const nights = new Set((after[`${role}Checks`] ?? []).map((r) => r.night));
    for (const row of before[`${role}Checks`] ?? []) {
      if (!nights.has(row.night)) lost.push({ kind: "checks", role, number: row.night });
    }
  }
  return lost;
}

// --- черновик и разобранный текст ------------------------------------------------------

// Во втором и следующих кругах бюллетени — только поделившие: лишние пустые кандидаты убираются.
function tiedRounds(votes) {
  const out = [];
  for (const round of votes) {
    const tied = out.length ? leaders(out[out.length - 1]) : [];
    const cast = round.filter((b) => b.voters.length).map((b) => b.target);
    const fits = tied.length > 1 && cast.length > 0 && cast.every((t) => tied.includes(t))
      && !sameSeats(round.map((b) => b.target), tied);
    out.push(fits ? tied.map((target) => ({ target, voters: round.find((b) => b.target === target)?.voters ?? [] })) : round);
  }
  return out;
}

// Не применяет итоги: черновик мог быть сохранён посреди правки.
export function adoptForm(form, meta) {
  const full = { ...emptyForm(), ...form };
  const days = full.days.map((d) => ({ ...blankDay(d.day), ...d, votes: tiedRounds(d.votes ?? []) }));
  return normalizeForm({ ...full, days }, meta);
}
