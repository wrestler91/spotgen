// Вкладка «Попил» дня 1: напарник 1-го, кто решил и кто голосовал за подъём.
import { commonBoard } from "../board/common.js";
import { button, el } from "../dom.js";
import { SEATS } from "../model.js";
import { FORM, format } from "../strings.js";
import { votesNeeded } from "../voting.js";
import { fieldBox, protocolRow } from "./rows.js";

const BLANK = Object.freeze({ partner: null, decidedBy: null });
const NEEDED = votesNeeded(SEATS.length);
const splitOf = (form) => form.split ?? BLANK;
const toggled = (seats, seat) => (seats.includes(seat) ? seats.filter((s) => s !== seat) : [...seats, seat].sort((a, b) => a - b));
const liftMode = (ui) => ui.mode === "lift";

export function board(ctx) {
  const { form, ui, setForm } = ctx;
  const base = commonBoard(ctx);
  const split = splitOf(form);
  const change = (next) => setForm((f) => ({ ...f, split: { ...splitOf(f), ...next(splitOf(f)) } }));
  const lift = liftMode(ui);
  const selected = lift ? split.voters ?? [] : split.partner ? [1, split.partner] : [];
  const seats = Object.fromEntries(Object.entries(base.seats).map(([n, seat]) => [n, {
    ...seat, selected: selected.includes(Number(n)), blocked: !lift && Number(n) === 1,
    reason: !lift && Number(n) === 1 ? FORM.split.firstFixed : seat.reason,
  }]));
  const decided = (by) => ({
    key: `split-by-${by}`, label: by === 1 ? FORM.split.by1 : FORM.split.by10,
    pressed: split.decidedBy === by, onClick: () => change(() => ({ decidedBy: by })),
  });
  return {
    ...base, seats,
    prompt: lift ? FORM.split.whoLifts : split.partner ? format(FORM.split.pair, { n: split.partner }) : FORM.split.whoPartner,
    centre: lift ? [] : [decided(1), decided(10)],
    onSeat: lift
      ? (seat) => change((s) => ({ voters: toggled(s.voters ?? [], seat) }))
      : (seat) => change((s) => ({ partner: s.partner === seat ? null : seat })),
  };
}

export function panel(container, { form, ui, setUi, setForm }) {
  const split = splitOf(form);
  const voters = split.voters ?? [];
  const unnamed = Boolean(split.lifted) && !voters.length;  // пара поднята по разбору текста без имён
  const lifted = voters.length ? voters.length >= NEEDED : Boolean(split.lifted);
  const row = (mode, mark, text, value) => protocolRow({
    key: `split-row-${mode}`, mark, text, value, active: liftMode(ui) === (mode === "lift"), onClick: () => setUi({ mode }),
  });
  const nodes = [
    el("p", "block-note", FORM.split.note),
    row("pair", split.partner ?? "?", FORM.split.onPair, split.decidedBy ? format(FORM.split.decided, { n: split.decidedBy }) : ""),
    row("lift", voters.length, FORM.split.voters, voters.join(", ")),
    el("p", "block-note", lifted ? FORM.split.lifted : FORM.split.stays),
  ];
  if (unnamed) {
    nodes.push(el("p", "notice-inline", format(FORM.split.nameVoters, { n: NEEDED })),
      button(FORM.split.stayed, () => setForm((f) => ({ ...f, split: { ...splitOf(f), lifted: false, voters: [] } })), "btn", "split-stayed"));
  }
  container.append(fieldBox("split", ...nodes));
}
