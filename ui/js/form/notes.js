// Заметки: фолы и договорённости на столе, факты стола текстом. Всё необязательно.
import { commonBoard } from "../board/common.js";
import { el, labelled, textArea } from "../dom.js";
import { SEATS, aliveAtNight, requiredNights } from "../model.js";
import { FORM, format } from "../strings.js";
import { setAgreement } from "./night.js";
import { chips, fieldBox, protocolRow } from "./rows.js";

const MODES = ["fouls", "agreement", "facts"];
const MAX_FOULS = 3;
const REMOVAL_FOULS = 4;

const activeMode = (ui) => (MODES.includes(ui.mode) ? ui.mode : MODES[0]);
const activeNight = ({ form, ui }) => {
  const nights = requiredNights(form);
  return nights.includes(ui.night) ? ui.night : nights[0] ?? null;
};
const removedByHost = (form, seat) => form.days.some((d) => (d.eliminated ?? []).some((e) => e.seat === seat && e.how === "removed"));

// Каждое нажатие добавляет фол; четвёртый возможен только у удалённого, дальше счёт обнуляется.
export function addFoul(form, seat) {
  const limit = removedByHost(form, seat) ? REMOVAL_FOULS : MAX_FOULS;
  const { [seat]: count = 0, ...rest } = form.fouls;
  return { ...form, fouls: count >= limit ? rest : { ...rest, [seat]: count + 1 } };
}

function agreementBoard(ctx) {
  const number = activeNight(ctx);
  if (number === null) return { prompt: FORM.agreement.noNights };
  const row = ctx.form.agreement.find((a) => a.night === number);
  const none = row?.seat === null;
  const alive = aliveAtNight(ctx.form, number);
  return {
    prompt: row?.seat ? format(FORM.agreement.done, { n: row.seat }) : none ? FORM.agreement.none : FORM.agreement.who,
    selected: row?.seat ? [row.seat] : [],
    blocked: SEATS.filter((s) => !alive.includes(s) && s !== row?.seat),
    centre: [{ key: "no-agreement", label: FORM.agreement.none, pressed: none,
      onClick: () => ctx.setForm((f) => setAgreement(f, number, none ? undefined : null)) }],
    onSeat: (seat) => ctx.setForm((f) => setAgreement(f, number, f.agreement.find((a) => a.night === number)?.seat === seat ? undefined : seat)),
  };
}

function modeBoard(ctx) {
  const mode = activeMode(ctx.ui);
  if (mode === "agreement") return agreementBoard(ctx);
  if (mode === "facts") return { prompt: FORM.notes.factsPrompt };
  return { prompt: FORM.notes.foulsPrompt, onSeat: (seat) => ctx.setForm((f) => addFoul(f, seat)) };
}

export function board(ctx) {
  const base = commonBoard(ctx);
  const { prompt, selected = [], blocked = [], onSeat = null, centre = [] } = modeBoard(ctx);
  const seats = Object.fromEntries(Object.entries(base.seats).map(([n, seat]) => {
    const off = blocked.includes(Number(n));
    return [n, { ...seat, selected: selected.includes(Number(n)), blocked: off, reason: off ? FORM.night.unavailable : seat.reason }];
  }));
  return { ...base, prompt, seats, onSeat, centre };
}

function factsBox({ form, setText }) {
  const lines = (text) => text.split("\n").map((l) => l.trim()).filter(Boolean);
  return labelled(FORM.notes.facts, textArea(form.tableFacts.join("\n"), FORM.notes.factsPlaceholder,
    (text) => setText(["tableFacts"], lines(text)), "table-facts", 6), { hint: FORM.notes.factsHint });
}

function agreementTabs(ctx) {
  const items = requiredNights(ctx.form).map((n) => ({ value: n, label: format(FORM.notes.night, { n }) }));
  return chips(items, activeNight(ctx), (night) => ctx.setUi({ night }), "agreement-night");
}

export function panel(container, ctx) {
  const { form, ui, setUi } = ctx;
  const active = activeMode(ui);
  const row = (mode, mark, text, value) => protocolRow({
    key: `notes-row-${mode}`, mark, text, value, active: mode === active, onClick: () => setUi({ mode }),
  });
  const fouls = Object.keys(form.fouls);
  const agreed = form.agreement.filter((a) => requiredNights(form).includes(a.night) && a.seat !== null);
  container.append(
    el("p", "block-note", FORM.notes.note),
    fieldBox("fouls", row("fouls", fouls.length, FORM.notes.fouls, fouls.join(", "))),
    fieldBox("agreement", row("agreement", agreed.length || "–", FORM.agreement.title, agreed.map((a) => `${a.night}: ${a.seat}`).join(", ")),
      ...(active === "agreement" ? [agreementTabs(ctx)] : [])),
    fieldBox("tableFacts", row("facts", form.tableFacts.length, FORM.notes.facts, ""),
      ...(active === "facts" ? [factsBox(ctx)] : [])),
  );
}
