// Модель формы: чистые функции без DOM. Каждое изменение возвращает новый объект.
// Правила обязательности повторяют сервер (spotgen/formspec.py); решает всё равно сервер.
import { GAP, format } from "./strings.js";
import { dayView, isCast } from "./voting.js";

export const SEATS = Object.freeze([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
export const CHECK_ROLES = Object.freeze(["sheriff", "don"]);
const POPIL_SIZES = [2, 3, 4];
const TOPIC_CRITICAL = "critical-round";
const TOPIC_LIFT = "raise-all";
const BEST_MOVE_SIZE = 3;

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

// Ночи, пока носитель роли жив.
function aliveCheckNights(form, role) {
  const holder = form.trueRoles?.[role];
  if (holder === null || holder === undefined) {
    return [];
  }
  const death = deathNight(form, holder);
  return requiredNights(form).filter((n) => death === null || n < death);
}

// Обязательные ночи: дону, нашедшему шерифа, дальше проверять некого.
export function checkNights(form, role) {
  const nights = aliveCheckNights(form, role);
  const sheriff = form.trueRoles?.sheriff;
  if (role !== "don" || sheriff === null || sheriff === undefined) {
    return nights;
  }
  const found = (form.donChecks ?? []).filter((r) => r.seat === sheriff).map((r) => r.night);
  const last = Math.min(...found);
  return nights.filter((n) => n <= last);
}

// Ночи, пока носитель жив, и ночь, в которую его убили: такую проверку сервер принимает.
export function allowedCheckNights(form, role) {
  const nights = aliveCheckNights(form, role);
  const holder = form.trueRoles?.[role];
  if (holder === null || holder === undefined) {
    return nights;
  }
  const death = deathNight(form, holder);
  const killedThen = (form.nights ?? []).some((n) => n.outcome === "killed" && n.seat === holder && n.night === death);
  return killedThen && requiredNights(form).includes(death) ? [...nights, death] : nights;
}

// Результат проверки по ролям; null — ролей пока не хватает.
export function checkResult(form, role, seat) {
  const roles = form.trueRoles ?? {};
  const mafia = roles.mafia ?? [];
  if (role === "don") {
    if (roles.sheriff === null || roles.sheriff === undefined) return null;
    return seat === roles.sheriff ? "sheriff" : "notSheriff";
  }
  if (seat === roles.don || mafia.includes(seat)) return "black";
  return roles.don === null || roles.don === undefined || mafia.length < 2 ? null : "red";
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

// Убитый ночью днём говорит прощальную речь: без выставлений и голоса.
export function farewellSeat(form, day) {
  return (form.nights ?? []).find((n) => n.outcome === "killed" && n.night === day - 1)?.seat ?? null;
}

export function speakersAtDay(form, day) {
  const alive = aliveAtDay(form, day);
  const farewell = farewellSeat(form, day);
  return SEATS.filter((s) => alive.includes(s) || s === farewell);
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

export function viewOfDay(form, number) {
  const day = entry(form.days, "day", number) ?? { day: number, nominations: [], votes: [] };
  const finished = visibleDays(form).some((d) => d.day === number && d.full);
  return dayView(day, nominees(day), aliveAtDay(form, number), finished);
}

// Момент голосования дня решения: null, vote, revote, lift или closed.
export function decisionMoment(form) {
  const { decision } = form;
  if (decision?.period !== "day" || decision.stage !== "vote") {
    return null;
  }
  const { rounds, chain } = viewOfDay(form, decision.number);
  if (chain.step === "round") {
    return chain.index === 0 || rounds.length === 0 ? "vote" : "revote";
  }
  return chain.step === "lift" ? "lift" : "closed";
}

export function questionTypes(meta, role, decision, moment = null) {
  if (!role || !decision) {
    return [];
  }
  if (moment === "lift") {
    return ["free"];
  }
  return meta.questionTypes[`${role}/${decision.period}/${decision.stage}`] ?? [];
}

export function topicsFor(meta, role) {
  return meta.topics.filter((t) => t.role === role);
}

// --- пропуски (только подсказка: решает сервер) ------------------------------------------

const listed = (seats) => [...seats].sort((a, b) => a - b).join(" и ");

function voteGap(form, number) {
  const { rounds, chain } = viewOfDay(form, number);
  const field = `days.${number}.votes`;
  if (chain.step === "lift") {
    return { field: `days.${number}.lift`, detail: format(GAP.lift, { seats: listed(chain.tied) }) };
  }
  if (chain.step === "round") {
    return chain.tied.length ? { field, detail: format(GAP.revote, { seats: listed(chain.tied) }) } : { field };
  }
  return rounds.length ? null : { field };
}

// В день решения круги необязательны, но начатый должен быть полным, а исход — открытым.
function decisionVoteGap(form, number) {
  const { rounds, chain } = viewOfDay(form, number);
  const field = `days.${number}.votes`;
  if (chain.step === "done") {
    return { field, detail: GAP.closed };
  }
  const partial = chain.step === "round" && chain.index < rounds.length && isCast(rounds[chain.index]);
  return partial ? { field } : null;
}

function dayIssues(form) {
  const issues = [];
  const required = new Set(requiredDays(form));
  for (const { day: number, full } of visibleDays(form)) {
    const nominations = entry(form.days, "day", number)?.nominations ?? [];
    const alive = new Set(aliveAtDay(form, number));
    const outsider = nominations.some((n) => !alive.has(n.by) || !alive.has(n.target));
    if ((required.has(number) && !nominations.length) || outsider) {
      issues.push({ field: `days.${number}.nominations` });
    }
    const gap = full ? voteGap(form, number)
      : form.decision.stage === "vote" ? decisionVoteGap(form, number) : null;
    if (gap) issues.push(gap);
  }
  for (const tag of form.speechTags ?? []) {
    if (!speakersAtDay(form, tag.day).includes(tag.speaker)) issues.push({ field: `days.${tag.day}.speeches` });
  }
  return issues;
}

function nightIssues(form) {
  const issues = [];
  for (const number of requiredNights(form)) {
    const night = entry(form.nights, "night", number);
    const killed = night?.outcome === "killed";
    const best = night?.bestMove?.seats.length ?? 0;
    const unfinished = !night?.outcome || (killed && night.seat === null);
    const gone = killed && night.seat !== null && !aliveAtNight(form, number).includes(night.seat);
    if (unfinished || gone || (killed && best > 0 && best < BEST_MOVE_SIZE)) {
      issues.push({ field: `nights.${number}` });
    }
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
  const found = form.decision ? [...dayIssues(form), ...nightIssues(form)] : [];
  for (const role of CHECK_ROLES) {
    if (checksIssue(form, role)) fields.push(`${role}Checks`);
  }
  const night = form.decision?.number;
  if (form.question?.type === "shoot" && form.decision?.period === "night"
      && !(form.agreement ?? []).some((a) => a.night === night)) {
    fields.push("agreement");
  }
  const all = [...fields.map((field) => ({ field })), ...found];
  const unique = [...new Map(all.map((i) => [i.field, i])).values()];
  return unique.map((issue) => ({ ...issue, code: "FORM_MISSING" }));
}

// --- подсказка темы ----------------------------------------------------------------------

export function suggestTopic(form, meta) {
  const role = heroRole(form);
  const slugs = new Set(topicsFor(meta, role).map((t) => t.slug));
  if (form.criticalRound === true && slugs.has(TOPIC_CRITICAL)) {
    return TOPIC_CRITICAL;
  }
  const decision = form.decision;
  const moment = decisionMoment(form);
  if (moment === "lift" && slugs.has(TOPIC_LIFT)) {
    return TOPIC_LIFT;
  }
  if (decision?.stage === "vote" && form.question?.type === "vote") {
    const count = moment === "revote"
      ? viewOfDay(form, decision.number).chain.tied.length
      : nominees(entry(form.days, "day", decision.number)).length;
    const slug = `popil-${count}`;
    if (POPIL_SIZES.includes(count) && slugs.has(slug)) {
      return slug;
    }
  }
  return null;
}

// Голоса дня в том виде, в котором их видит цепочка; ключ liftVoters — только если о подъёме спросили.
function requestDay(form, { liftVoters, ...day }) {
  const view = viewOfDay(form, day.day);
  const lift = view.lift ? { liftVoters: view.lift } : {};
  return { ...day, votes: view.rounds.filter(isCast), ...lift };
}

const requestNight = (night) => (night.bestMove && !night.bestMove.seats.length ? { ...night, bestMove: null } : night);

// Что уходит на сервер (форма уже прошла settleForm). Незавершённый попил — это отсутствие попила.
export function toRequest(form) {
  const split = form.split?.partner && form.split?.decidedBy ? form.split : null;
  return {
    ...form, split,
    days: form.days.map((day) => requestDay(form, day)),
    nights: form.nights.map(requestNight),
  };
}
