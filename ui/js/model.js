// Модель формы: чистые функции без DOM. Каждое изменение возвращает новый объект.
// Правила обязательности повторяют сервер (spotgen/formspec.py); решает всё равно сервер.

export const SEATS = Object.freeze([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
export const CHECK_ROLES = Object.freeze(["sheriff", "don"]);
const POPIL_SIZES = [2, 3, 4];
const TOPIC_CRITICAL = "critical-round";

const range = (from, to) => (from > to ? [] : Array.from({ length: to - from + 1 }, (_, i) => from + i));
const unique = (items) => [...new Set(items)];

export function emptyForm() {
  return {
    heroSeat: null,
    expectedRole: null,
    trueRoles: { sheriff: null, don: null, mafia: [] },
    topic: null,
    decision: null,
    question: null,
    criticalRound: null,
    split: null,
    days: [],
    nights: [],
    sheriffChecks: [],
    donChecks: [],
    agreement: [],
    speechTags: [],
    tableFacts: [],
    fouls: {},
  };
}

export function setIn(value, path, next) {
  if (path.length === 0) {
    return next;
  }
  const [key, ...rest] = path;
  const copy = Array.isArray(value) ? [...value] : { ...value };
  copy[key] = setIn(value[key], rest, next);
  return copy;
}

export function heroRole(form) {
  const seat = form.heroSeat;
  if (seat === null || seat === undefined) {
    return null;
  }
  const roles = form.trueRoles ?? {};
  if (roles.sheriff === seat) return "sheriff";
  if (roles.don === seat) return "don";
  if ((roles.mafia ?? []).includes(seat)) return "mafia";
  return "peaceful";
}

// --- что показывать и что обязательно ---------------------------------------------------

export function visibleDays(form) {
  const decision = form.decision;
  if (!decision) {
    return [];
  }
  if (decision.period === "night") {
    return range(2, decision.number).map((day) => ({ day, full: true, nominationsRequired: false }));
  }
  const days = range(2, decision.number - 1).map((day) => ({ day, full: true, nominationsRequired: false }));
  const required = decision.stage === "vote" || form.question?.type === "vote";
  days.push({ day: decision.number, full: false, nominationsRequired: required });
  return days;
}

export function requiredDays(form) {
  return visibleDays(form).filter((d) => d.full || d.nominationsRequired).map((d) => d.day);
}

export function requiredNights(form) {
  return form.decision ? range(1, form.decision.number - 1) : [];
}

const entry = (items, key, number) => (items ?? []).find((item) => item[key] === number);

// Места, поднятые в день 1 вместе с попиленным напарником.
export function liftedSeats(form) {
  const { partner, lifted } = form.split ?? {};
  return lifted && partner ? [1, partner] : [];
}

function deathNight(form, holder) {
  const killed = (form.nights ?? []).find((n) => n.outcome === "killed" && n.seat === holder);
  const voted = (form.days ?? []).find((d) => (d.eliminated ?? []).some((e) => e.seat === holder));
  const stamps = [liftedSeats(form).includes(holder) ? 1 : undefined, killed?.night, voted?.day].filter((n) => n !== undefined);
  return stamps.length ? Math.min(...stamps) : null;
}

export function checkNights(form, role) {
  const holder = form.trueRoles?.[role];
  if (holder === null || holder === undefined) {
    return [];
  }
  const death = deathNight(form, holder);
  return requiredNights(form).filter((n) => death === null || n < death);
}

export function aliveAtDay(form, day) {
  const gone = new Set(day > 1 ? liftedSeats(form) : []);
  for (const n of form.nights ?? []) {
    if (n.outcome === "killed" && n.night < day) gone.add(n.seat);
  }
  for (const d of form.days ?? []) {
    if (d.day < day) (d.eliminated ?? []).forEach((e) => gone.add(e.seat));
  }
  return SEATS.filter((s) => !gone.has(s));
}

export function aliveAtNight(form, night) {
  const gone = new Set(liftedSeats(form));
  for (const n of form.nights ?? []) {
    if (n.outcome === "killed" && n.night < night) gone.add(n.seat);
  }
  for (const d of form.days ?? []) {
    if (d.day <= night) (d.eliminated ?? []).forEach((e) => gone.add(e.seat));
  }
  return SEATS.filter((s) => !gone.has(s));
}

export function nominees(day) {
  return unique((day?.nominations ?? []).map((n) => n.target));
}

export function questionTypes(meta, role, decision) {
  if (!role || !decision) {
    return [];
  }
  return meta.questionTypes[`${role}/${decision.period}/${decision.stage}`] ?? [];
}

export function topicsFor(meta, role) {
  return meta.topics.filter((t) => t.role === role);
}

// --- пропуски (только подсказка: решает сервер) ------------------------------------------

function structureIssues(form) {
  const issues = [];
  for (const number of requiredDays(form)) {
    const day = entry(form.days, "day", number);
    const full = visibleDays(form).find((d) => d.day === number).full;
    if (!(day?.nominations ?? []).length) issues.push(`days.${number}.nominations`);
    if (full && !(day?.votes ?? []).some((round) => round.some((b) => b.voters.length))) {
      issues.push(`days.${number}.votes`);
    }
  }
  for (const number of requiredNights(form)) {
    const night = entry(form.nights, "night", number);
    if (!night?.outcome || (night.outcome === "killed" && night.seat === null)) issues.push(`nights.${number}`);
  }
  return issues;
}

function rolesIssue(form) {
  const roles = form.trueRoles ?? {};
  return roles.sheriff === null || roles.don === null || (roles.mafia ?? []).length < 2;
}

function checksIssue(form, role) {
  const rows = form[`${role}Checks`] ?? [];
  return checkNights(form, role).some((n) => !rows.some((r) => r.night === n));
}

export function presenceIssues(form) {
  const fields = [];
  if (form.heroSeat === null) fields.push("heroSeat");
  if (rolesIssue(form)) fields.push("trueRoles");
  if (!form.topic) fields.push("topic");
  if (!form.decision) fields.push("decision");
  if (!form.question?.text?.trim()) fields.push("question");
  if (!form.split?.partner || !form.split?.decidedBy) fields.push("split");
  if (form.decision) fields.push(...structureIssues(form));
  for (const role of CHECK_ROLES) {
    if (checksIssue(form, role)) fields.push(`${role}Checks`);
  }
  const night = form.decision?.number;
  if (form.question?.type === "shoot" && form.decision?.period === "night"
      && !(form.agreement ?? []).some((a) => a.night === night)) {
    fields.push("agreement");
  }
  return fields.map((field) => ({ field, code: "FORM_MISSING" }));
}

// --- подсказка темы ----------------------------------------------------------------------

export function suggestTopic(form, meta) {
  const role = heroRole(form);
  const slugs = new Set(topicsFor(meta, role).map((t) => t.slug));
  if (form.criticalRound === true && slugs.has(TOPIC_CRITICAL)) {
    return TOPIC_CRITICAL;
  }
  const decision = form.decision;
  if (decision?.stage === "vote" && form.question?.type === "vote") {
    const count = nominees(entry(form.days, "day", decision.number)).length;
    const slug = `popil-${count}`;
    if (POPIL_SIZES.includes(count) && slugs.has(slug)) {
      return slug;
    }
  }
  return null;
}

// --- приведение формы к виду, который можно показать --------------------------------------

const blankDay = (day) => ({ day, nominations: [], votes: [], eliminated: [] });
const blankNight = (night) => ({ night, outcome: null, seat: null });

function syncVotes(form, day) {
  const targets = nominees(day);
  if (targets.length === 0) {
    return { ...day, votes: [] };
  }
  const alive = new Set(aliveAtDay(form, day.day));
  const rounds = day.votes.length ? day.votes : [[]];
  const votes = rounds.map((round) => targets.map((target) => ({
    target,
    voters: (round.find((b) => b.target === target)?.voters ?? []).filter((v) => alive.has(v)),
  })));
  return { ...day, votes };
}

function syncBlocks(form) {
  // в день решения голосования ещё не было: скрытые голоса и уходы не храним
  const days = visibleDays(form).map((d) => {
    const day = entry(form.days, "day", d.day) ?? blankDay(d.day);
    return d.full ? day : { ...day, votes: [], eliminated: [] };
  });
  const nights = requiredNights(form).map((n) => entry(form.nights, "night", n) ?? blankNight(n));
  const shaped = { ...form, days, nights };
  const full = new Set(visibleDays(form).filter((d) => d.full).map((d) => d.day));
  return { ...shaped, days: days.map((d) => (full.has(d.day) ? syncVotes(shaped, d) : d)) };
}

function syncChecks(form) {
  const next = { ...form };
  for (const role of CHECK_ROLES) {
    const nights = new Set(checkNights(form, role));
    next[`${role}Checks`] = (form[`${role}Checks`] ?? []).filter((row) => nights.has(row.night));
  }
  return next;
}

function syncQuestion(form, meta) {
  const allowed = questionTypes(meta, heroRole(form), form.decision);
  const question = form.question;
  if (allowed.length === 0) {
    return form;
  }
  if (!question) {
    return { ...form, question: { type: allowed[0], text: meta.questionDefaults[allowed[0]] } };
  }
  if (allowed.includes(question.type)) {
    return form;
  }
  const defaults = Object.values(meta.questionDefaults);
  const text = !question.text || defaults.includes(question.text) ? meta.questionDefaults[allowed[0]] : question.text;
  return { ...form, question: { ...question, type: allowed[0], text } };
}

function syncTopic(form, meta) {
  const slugs = new Set(topicsFor(meta, heroRole(form)).map((t) => t.slug));
  const valid = form.topic && slugs.has(form.topic) ? form.topic : null;
  return { ...form, topic: valid ?? suggestTopic(form, meta) };
}

export function normalizeForm(form, meta) {
  return syncTopic(syncQuestion(syncChecks(syncBlocks(form)), meta), meta);
}

// Круг без единого голоса — заготовка бюллетеней (в день решения их не видно), а не голосование.
const castRounds = (day) => ({ ...day, votes: day.votes.filter((round) => round.some((b) => b.voters.length > 0)) });

// Что уходит на сервер: незавершённый попил (одно из двух полей) — это отсутствие попила.
export function toRequest(form) {
  const split = form.split?.partner && form.split?.decidedBy ? form.split : null;
  return { ...form, split, days: form.days.map(castRounds) };
}
