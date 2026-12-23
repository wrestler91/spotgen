// Вкладка «Голосование»: круги по цепочке, подъём, удаление ведущим и вычисленный итог.
import { commonBoard } from "../board/common.js";
import { button, el, iconButton, removeAt } from "../dom.js";
import { aliveAtDay, decisionMoment, nominees, viewOfDay, visibleDays } from "../model.js";
import { BOARD, FORM, format, plural } from "../strings.js";
import { castVote, votesNeeded, writeRound } from "../voting.js";
import { dayOf, updateDay } from "./day.js";
import { chips, fieldBox, protocolRow } from "./rows.js";

const listed = (seats) => [...seats].sort((a, b) => a - b).join(", ");
const votedOut = (day) => day.eliminated.filter((e) => e.how === "voted").map((e) => e.seat);
const sameSeats = (a, b) => a.length === b.length && a.every((seat) => b.includes(seat));

function context(ctx) {
  const { form, step } = ctx;
  const view = viewOfDay(form, step.number);
  return {
    ...ctx, view, day: dayOf(form, step.number), alive: aliveAtDay(form, step.number),
    full: visibleDays(form).some((d) => d.day === step.number && d.full),
  };
}

// Что показывается: номер круга, "lift", "remove" или null, если голосовать не по чему.
export function activePart({ ui, view, full }) {
  if (ui.mode === "remove" && full) return "remove";
  if (ui.mode === "lift" && view.lift !== undefined) return "lift";
  if (Number.isInteger(ui.mode) && ui.mode < view.rounds.length) return ui.mode;
  const { chain, rounds } = view;
  if (chain.step === "lift" && full) return "lift";
  if (chain.step === "round" && chain.index < rounds.length) return chain.index;
  return rounds.length ? rounds.length - 1 : null;
}

const roundName = (index) => (index === 0 ? format(FORM.day.round, { n: 1 })
  : format(FORM.day.revote, { n: index > 1 ? ` ${index}` : "" }));

function castBallot(form, number, index, voter, target) {
  const view = viewOfDay(form, number);
  const round = view.rounds[index];
  const same = round.find((b) => b.target === target)?.voters.includes(voter);
  return updateDay(form, number, (d) => writeRound(d, view, index, castVote(round, voter, same ? null : target)));
}

function assignRest(form, number, index, target) {
  const view = viewOfDay(form, number);
  const voted = new Set(view.rounds[index].flatMap((b) => b.voters));
  const round = aliveAtDay(form, number).filter((s) => !voted.has(s))
    .reduce((next, voter) => castVote(next, voter, target), view.rounds[index]);
  return updateDay(form, number, (d) => writeRound(d, view, index, round));
}

// Следующий шаг цепочки, если он уже появился, а на экране ещё предыдущий.
function forward({ view, setUi, full }, index) {
  if (index + 1 < view.rounds.length) {
    return { key: "go-next", label: format(FORM.day.goto, { name: roundName(index + 1) }), onClick: () => setUi({ mode: index + 1, armed: null }) };
  }
  return view.chain.step === "lift" && full
    ? { key: "go-next", label: format(FORM.day.goto, { name: FORM.day.liftTab }), onClick: () => setUi({ mode: "lift", armed: null }) }
    : null;
}

function roundBoard(data, index) {
  const { view, ui, step, alive, setForm, setUi } = data;
  const round = view.rounds[index];
  const targets = round.map((b) => b.target);
  const target = targets.includes(ui.armed) ? ui.armed : null;
  const voteOf = (seat) => round.find((b) => b.voters.includes(seat))?.target;
  const rest = alive.filter((s) => voteOf(s) === undefined);
  const centre = target ? [
    ...(rest.length ? [{ key: "rest", label: format(FORM.day.rest, { n: target }),
      onClick: () => { setUi({ mode: index }); setForm((f) => assignRest(f, step.number, index, target)); } }] : []),
    { key: "other", label: FORM.day.other, onClick: () => setUi({ armed: null }) },
  ] : [];
  return {
    prompt: target ? format(FORM.day.against, { n: target }) : FORM.day.pickTarget,
    centre: [...centre, forward(data, index)].filter(Boolean),
    arrows: round.flatMap((b) => b.voters.map((from) => ({ from, to: b.target, kind: "vote", strong: b.target === target }))),
    seat: (n) => ({
      armed: n === target,
      selected: target !== null && voteOf(n) === target,
      blocked: target === null && !targets.includes(n),
      caption: voteOf(n) === undefined ? FORM.day.notVoted : format(FORM.day.votedFor, { n: voteOf(n) }),
      badge: targets.includes(n) ? plural(round.find((b) => b.target === n).voters.length, BOARD.badges.votes) : "",
      badgeShort: targets.includes(n) ? String(round.find((b) => b.target === n).voters.length) : "",
    }),
    onSeat: (seat) => {
      if (target === null) return setUi({ armed: seat, mode: index });
      setUi({ mode: index });
      return setForm((f) => castBallot(f, step.number, index, seat, target));
    },
  };
}

const toggled = (seats, seat) => (seats.includes(seat) ? seats.filter((s) => s !== seat) : [...seats, seat].sort((a, b) => a - b));

function liftBoard({ view, step, setForm }) {
  const voters = view.lift ?? [];
  const write = (liftVoters) => setForm((f) => updateDay(f, step.number, () => ({ liftVoters })));
  return {
    prompt: format(FORM.day.lift, { seats: listed(view.chain.tied) }),
    centre: [{ key: "lift-none", label: FORM.day.noLift, pressed: view.lift?.length === 0, onClick: () => write([]) }],
    seat: (n) => ({ selected: voters.includes(n) }),
    onSeat: (seat) => write(toggled(voters, seat)),
  };
}

function removeBoard({ view, day, step, setForm, setUi }) {
  const leaving = new Set([...view.chain.out, ...day.eliminated.map((e) => e.seat)]);
  return {
    prompt: FORM.day.whoRemoved,
    seat: (n) => ({ blocked: leaving.has(n) }),
    onSeat: (seat) => {
      setUi({ mode: null });
      setForm((f) => updateDay(f, step.number, (d) => ({ eliminated: [...d.eliminated, { seat, how: "removed" }] })));
    },
  };
}

export function board(ctx) {
  const data = context(ctx);
  const base = commonBoard(ctx);
  const part = activePart(data);
  if (part === null) return { ...base, prompt: FORM.day.noNominees };
  const make = { lift: liftBoard, remove: removeBoard }[part] ?? ((d) => roundBoard(d, part));
  const { prompt, centre = [], arrows = [], seat, onSeat } = make(data);
  const seats = Object.fromEntries(Object.entries(base.seats).map(([n, view]) => {
    if (view.gone) return [n, view];
    const changes = seat(Number(n));
    return [n, { ...view, ...changes, reason: changes.blocked ? FORM.night.unavailable : view.reason }];
  }));
  return { ...base, seats, prompt, centre, arrows, onSeat };
}

// Итог по текущей цепочке; пока она не закончена, записанный исход помечен как неподтверждённый.
export function outcomeText(view, day) {
  const { chain } = view;
  const stored = votedOut(day);
  if (chain.step !== "done") {
    return stored.length ? format(FORM.day.unconfirmed, { seats: listed(stored) }) : FORM.day.unknown;
  }
  const text = chain.out.length ? format(FORM.day.out, { seats: listed(chain.out), why: FORM.day.why[chain.reason] })
    : format(FORM.day.stay, { why: FORM.day.why[chain.reason] });
  return sameSeats(stored, chain.out) ? text : `${text} ${FORM.day.pending}`;
}

function partTabs(data, part) {
  const { view, setUi, full } = data;
  const items = view.rounds.map((_, i) => ({ value: i, label: roundName(i) }));
  if (view.lift !== undefined && full) items.push({ value: "lift", label: FORM.day.liftTab });
  return chips(items, part, (mode) => setUi({ mode, armed: null }), "part");
}

function partRows(data, part) {
  const { view, ui, alive, setUi } = data;
  if (part === "lift") {
    const count = view.lift?.length ?? 0;
    return [fieldBox(`days.${data.step.number}.lift`,
      el("p", "block-note", format(FORM.day.liftCount, { count, needed: votesNeeded(alive.length) })))];
  }
  if (!Number.isInteger(part)) return [];
  return view.rounds[part].map((b) => protocolRow({
    key: `ballot-${b.target}`, mark: b.target, value: b.voters.length,
    text: b.voters.length ? format(FORM.day.votes, { seats: listed(b.voters) }) : FORM.day.noVotes,
    active: ui.armed === b.target, onClick: () => setUi({ armed: b.target, mode: part }),
  }));
}

// День решения: момент, на котором стоит игра, и кнопки «сыгран / убрать круг».
function decisionPart({ form, view, step, setForm, setUi }) {
  const { rounds, chain } = view;
  const moment = decisionMoment(form);
  const nodes = [el("p", "block-note", FORM.day.moment[moment])];
  const write = (votes) => { setUi({ mode: null, armed: null }); setForm((f) => updateDay(f, step.number, (d) => ({ votes: votes(d.votes) }))); };
  if (chain.step === "round" && chain.index === rounds.length) {
    nodes.push(button(format(FORM.day.addPlayed, { n: rounds.length + 1 }),
      () => write((votes) => [...votes.slice(0, rounds.length), []]), "btn", "round-add"));
  }
  if (rounds.length) {
    nodes.push(button(format(FORM.day.removeRound, { n: rounds.length }),
      () => write((votes) => votes.slice(0, rounds.length - 1)), "btn", "round-del"));
  }
  return nodes;
}

function outcomePart({ view, day, step, ui, setForm, setUi }) {
  const removed = day.eliminated.map((e, index) => ({ e, index })).filter(({ e }) => e.how === "removed").map(({ e, index }) => {
    const line = el("div", "row-line");
    line.append(el("span", "proto-text", format(FORM.day.removed, { seat: e.seat })),
      iconButton(format(FORM.day.removeRemoved, { seat: e.seat }),
        () => setForm((f) => updateDay(f, step.number, (d) => ({ eliminated: removeAt(d.eliminated, index) }))), `removed-del-${e.seat}`));
    return line;
  });
  const toggle = button(FORM.day.addRemoved, () => setUi({ mode: ui.mode === "remove" ? null : "remove", armed: null }), "btn", "remove-mode");
  toggle.setAttribute("aria-pressed", String(ui.mode === "remove"));
  return fieldBox(`days.${step.number}.eliminated`,
    el("h3", "part-title", FORM.day.outcome), el("p", "outcome-line", outcomeText(view, day)),
    ...removed, toggle, el("p", "block-note", FORM.day.removedNote));
}

export function panel(container, ctx) {
  const data = context(ctx);
  const part = activePart(data);
  const field = `days.${ctx.step.number}.votes`;
  if (!nominees(data.day).length) {
    container.append(fieldBox(field, el("p", "block-note", FORM.day.noNominees)));
    return;
  }
  const whole = data.view.chain.reason === "whole-table" ? [el("p", "notice-inline", FORM.day.wholeTable)] : [];
  container.append(fieldBox(field, partTabs(data, part), ...partRows(data, part), ...whole, ...(data.full ? [] : decisionPart(data))));
  if (data.full) container.append(outcomePart(data));
}
