// Прошедшая ночь и ночь решения: активная строка протокола решает, что делает клик по месту.
import { commonBoard } from "../board/common.js";
import { el } from "../dom.js";
import { CHECK_ROLES, SEATS, aliveAtNight, allowedCheckNights, checkNights, checkResult, heroRole } from "../model.js";
import { FORM, ROLE_LABEL, format } from "../strings.js";
import { fieldBox, protocolRow } from "./rows.js";

const BEST_MOVE_SIZE = 3;
const DEFAULT_RESULT = Object.freeze({ sheriff: "red", don: "notSheriff" });

const nightOf = (form, number) => form.nights.find((n) => n.night === number);
const checkRowOf = (form, role, number) => (form[`${role}Checks`] ?? []).find((r) => r.night === number);
const agreementOf = (form, number) => (form.agreement ?? []).find((a) => a.night === number);
const without = (rows, number) => (rows ?? []).filter((r) => r.night !== number);
const byNight = (rows) => [...rows].sort((a, b) => a.night - b.night);

function updateNight(form, number, patch) {
  return { ...form, nights: form.nights.map((n) => (n.night === number ? { ...n, ...patch } : n)) };
}

// seat: номер, null — «проверки не было», undefined — запись убрать.
function setCheck(form, role, number, seat) {
  const key = `${role}Checks`;
  const others = without(form[key], number);
  if (seat === undefined) return { ...form, [key]: others };
  const result = checkResult(form, role, seat) ?? checkRowOf(form, role, number)?.result ?? DEFAULT_RESULT[role];
  return { ...form, [key]: byNight([...others, { night: number, seat, result }]) };
}

export function setAgreement(form, number, seat) {
  const others = without(form.agreement, number);
  return { ...form, agreement: seat === undefined ? others : byNight([...others, { night: number, seat }]) };
}

// Кого носитель роли не может проверить этой ночью.
export function blockedForCheck(form, role, number) {
  const alive = new Set(aliveAtNight(form, number));
  const earlier = new Set((form[`${role}Checks`] ?? []).filter((r) => r.night < number).map((r) => r.seat));
  const night = nightOf(form, number);
  const firstVictim = role === "don" && number === 1 && night?.outcome === "killed" ? night.seat : null;
  return new Set(SEATS.filter((s) => s === form.trueRoles[role] || s === firstVictim || earlier.has(s) || !alive.has(s)));
}

// Лучший ход один за игру.
const bestElsewhere = (form, number) => form.nights.find((n) => n.night !== number && n.bestMove?.seats.length);

function modesOf(form, step) {
  if (step.kind === "decision-night") return heroRole(form) === "sheriff" ? [] : ["agreement"];
  const order = heroRole(form) === "don" ? [...CHECK_ROLES].reverse() : CHECK_ROLES;  // строка героя первой
  return ["kill", ...order, "best", "agreement"];
}

function activeMode(ctx) {
  const modes = modesOf(ctx.form, ctx.step);
  return modes.includes(ctx.ui.mode) ? ctx.ui.mode : modes[0] ?? null;
}

// --- что делает каждая строка на столе: {prompt, selected, blocked, onSeat, centre, arrows} ----

// Стреляет дон, а без него — первый живой мафиози.
const shooter = ({ trueRoles }, alive) => [trueRoles.don, ...(trueRoles.mafia ?? [])].find((s) => alive.includes(s));

function killMode({ form, setForm, step }) {
  const night = nightOf(form, step.number);
  const alive = aliveAtNight(form, step.number);
  const miss = night?.outcome === "miss";
  const from = shooter(form, alive);
  const toggleMiss = () => setForm((f) => updateNight(f, step.number, { outcome: miss ? null : "miss", seat: null, bestMove: null }));
  return {
    prompt: miss ? FORM.night.missed : night?.seat ? format(FORM.night.victim, { n: night.seat }) : FORM.night.who,
    selected: night?.seat ? [night.seat] : [],
    arrows: from && night?.seat ? [{ from, to: night.seat, kind: "kill", strong: true }] : [],
    blocked: SEATS.filter((s) => !alive.includes(s)),
    centre: step.number > 1 ? [{ key: "miss", label: FORM.night.miss, pressed: miss, onClick: toggleMiss }] : [],
    onSeat: (seat) => setForm((f) => {
      const same = nightOf(f, step.number).seat === seat;
      return updateNight(f, step.number, { outcome: same ? null : "killed", seat: same ? null : seat, bestMove: null });
    }),
  };
}

function checkMode({ form, setForm, step }, role) {
  const holder = form.trueRoles[role];
  if (holder === null) return { prompt: FORM.checks.noHolder };
  if (!allowedCheckNights(form, role).includes(step.number)) return { prompt: format(FORM.checks.notNeeded, { role: ROLE_LABEL[role] }) };
  const row = checkRowOf(form, role, step.number);
  const none = row?.seat === null;
  const result = row?.seat ? FORM.checks.results[checkResult(form, role, row.seat) ?? row.result] : "";
  return {
    prompt: row?.seat ? format(FORM.checks.done, { role: ROLE_LABEL[role], n: row.seat, result })
      : none ? FORM.checks.none : format(FORM.checks.who, { role: ROLE_LABEL[role] }),
    selected: row?.seat ? [row.seat] : [],
    blocked: [...blockedForCheck(form, role, step.number)],
    centre: [{ key: "no-check", label: FORM.checks.none, pressed: none,
      onClick: () => setForm((f) => setCheck(f, role, step.number, none ? undefined : null)) }],
    onSeat: (seat) => setForm((f) => setCheck(f, role, step.number, checkRowOf(f, role, step.number)?.seat === seat ? undefined : seat)),
    arrows: row?.seat ? [{ from: holder, to: row.seat, kind: "check", strong: true }] : [],
  };
}

function bestPrompt(night, taken) {
  if (taken) return format(FORM.night.bestTaken, { n: taken.night });
  if (night?.outcome !== "killed" || !night.seat) return FORM.night.bestNeedsVictim;
  const count = night.bestMove?.seats.length ?? 0;
  if (count === BEST_MOVE_SIZE) return format(FORM.night.bestDone, { n: night.seat });
  return format(FORM.night.bestLeft, { n: night.seat, left: BEST_MOVE_SIZE - count });
}

function bestMode({ form, setForm, step }) {
  const night = nightOf(form, step.number);
  const taken = bestElsewhere(form, step.number);
  const chosen = night?.bestMove?.seats ?? [];
  const prompt = bestPrompt(night, night?.bestMove ? null : taken);
  if (night?.outcome !== "killed" || !night.seat || (taken && !night.bestMove)) return { prompt };
  return {
    prompt,
    selected: chosen,
    blocked: [night.seat],
    onSeat: (seat) => setForm((f) => {
      const seats = nightOf(f, step.number).bestMove?.seats ?? [];
      if (!seats.includes(seat) && seats.length >= BEST_MOVE_SIZE) return f;
      const next = seats.includes(seat) ? seats.filter((s) => s !== seat) : [...seats, seat].sort((a, b) => a - b);
      return updateNight(f, step.number, { bestMove: next.length ? { seats: next } : null });
    }),
    arrows: chosen.map((to) => ({ from: night.seat, to, kind: "best", strong: true })),
  };
}

function agreementMode({ form, setForm, step }) {
  const row = agreementOf(form, step.number);
  const none = row?.seat === null;
  const alive = aliveAtNight(form, step.number);
  return {
    prompt: row?.seat ? format(FORM.agreement.done, { n: row.seat }) : none ? FORM.agreement.none : FORM.agreement.who,
    selected: row?.seat ? [row.seat] : [],
    blocked: SEATS.filter((s) => !alive.includes(s) && s !== row?.seat),
    centre: [{ key: "no-agreement", label: FORM.agreement.none, pressed: none,
      onClick: () => setForm((f) => setAgreement(f, step.number, none ? undefined : null)) }],
    onSeat: (seat) => setForm((f) => setAgreement(f, step.number, agreementOf(f, step.number)?.seat === seat ? undefined : seat)),
  };
}

const MODES = Object.freeze({
  kill: killMode, best: bestMode, agreement: agreementMode,
  sheriff: (ctx) => checkMode(ctx, "sheriff"), don: (ctx) => checkMode(ctx, "don"),
});

export function board(ctx) {
  const base = commonBoard(ctx);
  const mode = activeMode(ctx);
  if (!mode) return { ...base, prompt: FORM.night.nothing };
  const { prompt, selected = [], blocked = [], onSeat = null, centre = [], arrows = [] } = MODES[mode](ctx);
  const seats = Object.fromEntries(Object.entries(base.seats).map(([n, seat]) => {
    const number = Number(n);
    const chosen = selected.includes(number);
    const off = !chosen && blocked.includes(number);
    return [n, { ...seat, selected: chosen, blocked: off, gone: seat.gone && !chosen, reason: seat.reason || (off ? FORM.night.unavailable : "") }];
  }));
  return { ...base, prompt, seats, onSeat, centre, arrows };
}

// --- строки протокола --------------------------------------------------------------------

function killRow(ctx) {
  const night = nightOf(ctx.form, ctx.step.number);
  const stale = night?.outcome === "killed" && night.seat !== null && !aliveAtNight(ctx.form, ctx.step.number).includes(night.seat);
  const row = {
    mark: night?.outcome === "miss" ? "0" : night?.seat ?? "?", text: FORM.night.kill,
    value: night?.outcome === "miss" ? FORM.night.miss : "",
  };
  const extra = stale ? [el("p", "notice-inline", format(FORM.night.stale, { n: night.seat }))] : [];
  return { field: `nights.${ctx.step.number}`, row, extra };
}

function checkRowView({ form, step }, role) {
  const holder = form.trueRoles[role];
  const row = checkRowOf(form, role, step.number);
  const needed = holder !== null && allowedCheckNights(form, role).includes(step.number);
  let value = "";
  if (holder === null) value = FORM.checks.noHolder;
  else if (!needed) value = FORM.checks.unneeded;
  else if (row) value = row.seat === null ? FORM.checks.none : FORM.checks.results[checkResult(form, role, row.seat) ?? row.result];
  else if (!checkNights(form, role).includes(step.number)) {
    const killed = nightOf(form, step.number);
    value = killed?.outcome === "killed" && killed.seat === holder ? FORM.checks.optional : FORM.checks.found;
  }
  return { field: `${role}Checks`, row: { mark: row?.seat ?? "–", text: FORM.checks.legend[role], value } };
}

function bestRow({ form, step }) {
  const seats = nightOf(form, step.number)?.bestMove?.seats ?? [];
  const taken = !seats.length && bestElsewhere(form, step.number);
  return {
    field: `nights.${step.number}`,
    row: { mark: seats.length || "–", text: FORM.night.best, value: taken ? format(FORM.night.bestTaken, { n: taken.night }) : seats.join(", ") },
  };
}

function agreementRow({ form, step }) {
  const row = agreementOf(form, step.number);
  const required = step.kind === "decision-night" && form.question?.type === "shoot";
  return {
    field: "agreement",
    row: {
      mark: row?.seat ?? "–", text: required ? `${FORM.agreement.title} *` : FORM.agreement.title,
      value: row?.seat === null ? FORM.agreement.none : "",
    },
  };
}

const ROWS = Object.freeze({
  kill: killRow, best: bestRow, agreement: agreementRow,
  sheriff: (ctx) => checkRowView(ctx, "sheriff"), don: (ctx) => checkRowView(ctx, "don"),
});

export function panel(container, ctx) {
  const active = activeMode(ctx);
  const modes = modesOf(ctx.form, ctx.step);
  const decision = ctx.step.kind === "decision-night";
  const note = !decision ? FORM.night.note : modes.length ? FORM.night.decisionNote : FORM.night.nothing;
  container.append(el("p", "block-note", note));
  for (const mode of modes) {
    const { field, row, extra = [] } = ROWS[mode](ctx);
    container.append(fieldBox(field, protocolRow({
      ...row, key: `night-row-${mode}`, active: mode === active, onClick: () => ctx.setUi({ mode }),
    }), ...extra));
  }
}
