// Вкладка «Выставления»: сначала кто, потом кого. Одно выставление на игрока.
import { commonBoard } from "../board/common.js";
import { el, iconButton, removeAt, replaceAt } from "../dom.js";
import { nominees, requiredDays, visibleDays } from "../model.js";
import { FORM, format } from "../strings.js";
import { dayOf, updateDay } from "./day.js";
import { fieldBox, protocolRow } from "./rows.js";

// Новое выставление того же игрока встаёт на место прежнего: порядок голосования сохраняется.
export function putNomination(nominations, by, target) {
  const index = nominations.findIndex((n) => n.by === by);
  return index < 0 ? [...nominations, { by, target }] : replaceAt(nominations, index, { by, target });
}

export function board(ctx) {
  const { form, ui, step, setForm, setUi } = ctx;
  const base = commonBoard(ctx);
  const nominations = dayOf(form, step.number)?.nominations ?? [];
  const armed = ui.armed;
  const own = nominations.find((n) => n.by === armed);
  const put = (target) => {
    setUi({ armed: null });
    setForm((f) => updateDay(f, step.number, (d) => ({ nominations: putNomination(d.nominations, armed, target) })));
  };
  const seats = armed ? { ...base.seats, [armed]: { ...base.seats[armed], armed: true } } : base.seats;
  return {
    ...base, seats,
    prompt: armed ? format(FORM.day.whom, { n: armed }) : FORM.day.who,
    centre: armed ? [{ key: "self", label: FORM.day.self, pressed: own?.target === armed, onClick: () => put(armed) }] : [],
    arrows: nominations.map((n) => ({ from: n.by, to: n.target, kind: "nom", strong: n.by === armed })),
    onSeat: (seat) => (!armed || seat === armed ? setUi({ armed: armed === seat ? null : seat }) : put(seat)),
  };
}

function notes(form, info) {
  const out = [];
  if (!info.full) {
    if (form.decision.stage !== "vote") out.push(FORM.day.nominationsOnly);
    if (form.question?.type === "vote") out.push(FORM.day.twoTargets);
  }
  return out.map((text) => el("p", "block-note", text));
}

export function panel(container, { form, ui, step, setForm, setUi }) {
  const day = dayOf(form, step.number);
  const nominations = day?.nominations ?? [];
  const listed = nominations.length
    ? [el("p", "nominee-list", format(FORM.day.nominees, { seats: nominees(day).join(", ") }))] : [];
  const info = visibleDays(form).find((d) => d.day === step.number);
  const required = requiredDays(form).includes(step.number) ? " *" : "";
  const rows = nominations.map((n, i) => {
    const line = el("div", "row-line");
    const remove = () => setForm((f) => updateDay(f, step.number, (d) => ({ nominations: removeAt(d.nominations, i) })));
    line.append(
      protocolRow({
        key: `nom-row-${n.by}`, mark: `${n.by} → ${n.target}`, text: n.by === n.target ? FORM.day.selfNamed : "",
        active: ui.armed === n.by, onClick: () => setUi({ armed: n.by }),
      }),
      iconButton(format(FORM.day.removeNomination, { by: n.by, target: n.target }), remove, `nom-del-${n.by}`),
    );
    return line;
  });
  container.append(fieldBox(`days.${step.number}.nominations`,
    el("h3", "part-title", `${FORM.day.nominations}${required}`),
    ...notes(form, info),
    ...listed,
    ...(rows.length ? rows : [el("p", "block-note", FORM.day.who)])));
}
