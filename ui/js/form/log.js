import { block, button, checkbox, el, iconButton, radio, removeAt, replaceAt, select, seatSelect } from "../dom.js";
import { SEATS, aliveAtDay, aliveAtNight, nominees, visibleDays } from "../model.js";
import { FORM } from "../strings.js";

const BEST_MOVE_SLOTS = 3;
const HOW = [{ value: "voted", label: FORM.day.how.voted }, { value: "removed", label: FORM.day.how.removed }];

export function render(container, form, meta, onChange) {
  container.append(splitBlock(form, onChange));
  const nights = new Map(form.nights.map((n, i) => [n.night, i]));
  const days = new Map(form.days.map((d, i) => [d.day, i]));
  const last = Math.max(0, ...nights.keys(), ...[...days.keys()].map((d) => d - 1));
  for (let k = 1; k <= last; k += 1) {
    if (nights.has(k)) container.append(nightBlock(form, nights.get(k), onChange));
    if (days.has(k + 1)) container.append(dayBlock(form, days.get(k + 1), onChange));
  }
}

function splitBlock(form, onChange) {
  const set = block(FORM.split.legend, "split", { required: true, note: FORM.split.note });
  const split = form.split ?? { partner: null, decidedBy: null };
  const apply = (next) => onChange({ ...form, split: next });
  const partner = seatSelect(SEATS.filter((s) => s !== 1), split.partner, "—", (p) => apply({ ...split, partner: p }), "split-partner");
  const decided = select(
    [{ value: "", label: "—" }, { value: 1, label: FORM.split.by1 }, { value: 10, label: FORM.split.by10 }],
    split.decidedBy, (v) => apply({ ...split, decidedBy: v === "" ? null : Number(v) }), "split-decided",
  );
  const row = el("div", "row");
  row.append(el("span", "row-label", FORM.split.partner), partner, el("span", "row-label", FORM.split.decidedBy), decided);
  set.append(row, liftVotes(split, apply), checkbox(FORM.split.lifted, Boolean(split.lifted), (lifted) => apply({ ...split, lifted }), "split-lifted"));
  return set;
}

function liftVotes(split, apply) {
  const voters = split.voters ?? [];
  const part = el("div", "part");
  const grid = el("div", "voter-grid");
  for (const seat of SEATS) {
    grid.append(checkbox(String(seat), voters.includes(seat), (on) => {
      const next = on ? [...voters, seat].sort((x, y) => x - y) : voters.filter((v) => v !== seat);
      apply({ ...split, voters: next });
    }, `split-voter-${seat}`));
  }
  part.append(el("h4", "part-title", FORM.split.voters), grid);
  return part;
}

// --- ночь --------------------------------------------------------------------------------

function nightBlock(form, index, onChange) {
  const night = form.nights[index];
  const set = block(FORM.night.legend.replace("{n}", night.night), `nights.${night.night}`, { required: true });
  const update = (next) => onChange({ ...form, nights: replaceAt(form.nights, index, { ...night, ...next }) });
  const name = `night-${night.night}`;
  const row = el("div", "row");
  row.append(radio(name, FORM.night.killed, night.outcome === "killed", () => update({ outcome: "killed" }), `${name}-killed`));
  if (night.night > 1) {  // промах в ночь 1 не используется
    row.append(radio(name, FORM.night.miss, night.outcome === "miss", () => update({ outcome: "miss", seat: null, bestMove: null }), `${name}-miss`));
  }
  if (night.outcome === "killed") {
    row.append(seatSelect(aliveAtNight(form, night.night), night.seat, "—", (seat) => update({ seat }), `${name}-seat`));
  }
  set.append(row);
  if (night.outcome === "killed" && night.seat !== null) set.append(bestMoveRow(night, name, update));
  return set;
}

function bestMoveRow(night, name, update) {
  const chosen = night.bestMove?.seats ?? [];
  const row = el("div", "row row-optional");
  row.append(el("span", "row-label", FORM.night.best));
  for (let i = 0; i < BEST_MOVE_SLOTS; i += 1) {
    const others = SEATS.filter((s) => s !== night.seat);
    row.append(seatSelect(others, chosen[i] ?? null, FORM.night.bestPick, (seat) => {
      const slots = [...chosen];
      slots[i] = seat;
      const seats = slots.filter((s) => s !== null && s !== undefined);
      update({ bestMove: seats.length ? { seats } : null });
    }, `${name}-best-${i}`));
  }
  return row;
}

// --- день --------------------------------------------------------------------------------

function dayBlock(form, index, onChange) {
  const day = form.days[index];
  const info = visibleDays(form).find((d) => d.day === day.day);
  const set = block(FORM.day.legend.replace("{n}", day.day), `days.${day.day}.nominations`, { required: info.full || info.nominationsRequired,
    note: info.full ? "" : FORM.day.nominationsOnly });
  const update = (next) => onChange({ ...form, days: replaceAt(form.days, index, { ...day, ...next }) });
  set.append(nominationsPart(form, day, update));
  if (info.full) {
    set.append(votesPart(form, day, update), eliminatedPart(form, day, update));
  }
  return set;
}

function addRow(label, controls, onAdd) {
  const row = el("div", "row row-add");
  row.append(...controls, button(label, onAdd, "btn btn-small"));
  return row;
}

function nominationsPart(form, day, update) {
  const part = el("div", "part");
  part.append(el("h4", "part-title", FORM.day.nominations));
  day.nominations.forEach((n, i) => {
    const row = el("div", "row row-item");
    row.append(el("span", "chip", `${n.by} → ${n.target}`),
      iconButton(`Убрать выставление ${n.by} → ${n.target}`, () => update({ nominations: removeAt(day.nominations, i) }), `nom-${day.day}-${i}`));
    part.append(row);
  });
  const alive = aliveAtDay(form, day.day);
  const by = seatSelect(alive, null, FORM.day.by, () => {}, `nom-${day.day}-by`);
  const target = seatSelect(alive, null, FORM.day.target, () => {}, `nom-${day.day}-target`);
  part.append(addRow(FORM.day.addNomination, [by, target], () => {
    if (by.value && target.value) {
      update({ nominations: [...day.nominations, { by: Number(by.value), target: Number(target.value) }] });
    }
  }));
  return part;
}

function votesPart(form, day, update) {
  const part = el("div", "part");
  part.dataset.field = `days.${day.day}.votes`;
  part.append(el("h4", "part-title", FORM.day.votes));
  if (nominees(day).length === 0) {
    part.append(el("p", "block-note", FORM.day.noNominees));
    return part;
  }
  const alive = aliveAtDay(form, day.day);
  day.votes.forEach((round, r) => {
    const box = el("div", "round");
    const head = el("div", "round-head");
    head.append(el("span", "round-title", FORM.day.round.replace("{n}", r + 1)));
    if (day.votes.length > 1) head.append(iconButton(`Убрать круг ${r + 1}`, () => update({ votes: removeAt(day.votes, r) }), `round-${day.day}-${r}`));
    box.append(head);
    round.forEach((ballot, b) => box.append(ballotRow(day, r, b, ballot, alive, update)));
    part.append(box);
  });
  part.append(button(FORM.day.addRound, () => update({ votes: [...day.votes, []] }), "btn btn-small"));
  return part;
}

function ballotRow(day, r, b, ballot, alive, update) {
  const row = el("div", "ballot");
  row.append(el("span", "ballot-target", FORM.day.voters.replace("{target}", ballot.target)));
  const grid = el("div", "voter-grid");
  for (const seat of alive) {
    grid.append(checkbox(String(seat), ballot.voters.includes(seat), (on) => {
      const voters = on ? [...ballot.voters, seat].sort((x, y) => x - y) : ballot.voters.filter((v) => v !== seat);
      const round = replaceAt(day.votes[r], b, { ...ballot, voters });
      update({ votes: replaceAt(day.votes, r, round) });
    }, `vote-${day.day}-${r}-${b}-${seat}`));
  }
  row.append(grid);
  return row;
}

function eliminatedPart(form, day, update) {
  const part = el("div", "part part-optional");
  part.append(el("h4", "part-title", FORM.day.eliminated));
  day.eliminated.forEach((e, i) => {
    const row = el("div", "row row-item");
    row.append(el("span", "chip", `${e.seat} — ${FORM.day.how[e.how]}`),
      iconButton(`Убрать выведенного ${e.seat}`, () => update({ eliminated: removeAt(day.eliminated, i) }), `elim-${day.day}-${i}`));
    part.append(row);
  });
  const seat = seatSelect(aliveAtDay(form, day.day), null, "—", () => {}, `elim-${day.day}-seat`);
  const how = select(HOW, "voted", () => {}, `elim-${day.day}-how`);
  part.append(addRow(FORM.day.addEliminated, [seat, how], () => {
    if (seat.value) update({ eliminated: [...day.eliminated, { seat: Number(seat.value), how: how.value }] });
  }));
  return part;
}
