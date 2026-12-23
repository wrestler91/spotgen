// Этап «Роли»: место выбирается на столе, роль — картой в центре стола.
import { commonBoard, roleOf } from "../board/common.js";
import { el } from "../dom.js";
import { heroRole } from "../model.js";
import { FORM, ROLE_LABEL, format } from "../strings.js";
import { fieldBox, protocolRow } from "./rows.js";

const CARDS = ["sheriff", "don", "mafia", "peaceful"];
const MAFIA_LIMIT = 2;

// Новые роли после назначения роли месту; null — третью мафию не назначить.
export function assignRole(trueRoles, seat, role) {
  const mafia = (trueRoles.mafia ?? []).filter((s) => s !== seat);
  const cleared = {
    sheriff: trueRoles.sheriff === seat ? null : trueRoles.sheriff,
    don: trueRoles.don === seat ? null : trueRoles.don,
    mafia,
  };
  if (role === "sheriff" || role === "don") return { ...cleared, [role]: seat };
  if (role !== "mafia") return cleared;
  return mafia.length < MAFIA_LIMIT ? { ...cleared, mafia: [...mafia, seat].sort((a, b) => a - b) } : null;
}

const missingRoles = ({ trueRoles }) => [
  trueRoles.sheriff === null && FORM.roles.whom.sheriff,
  trueRoles.don === null && FORM.roles.whom.don,
  (trueRoles.mafia ?? []).length < MAFIA_LIMIT && FORM.roles.whom.mafia,
].filter(Boolean);

function prompt(form, ui) {
  if (ui.refused) return FORM.roles.thirdMafia;
  if (ui.armed) return format(FORM.roles.who, { n: ui.armed });
  const left = missingRoles(form);
  return left.length ? format(FORM.roles.left, { list: left.join(", ") }) : FORM.roles.done;
}

// Карты ролей выбранного места — в центре стола.
function cards({ form, ui, setForm, setUi }) {
  // «Мирный» отмечен, только когда все особые роли названы: до того про место ничего не известно
  const current = roleOf(form, ui.armed);
  const known = missingRoles(form).length === 0;
  return CARDS.map((role) => ({
    key: `card-${role}`, card: role, label: ROLE_LABEL[role],
    pressed: current === role && (role !== "peaceful" || known),
    onClick: () => {
      if (!assignRole(form.trueRoles, ui.armed, role)) return setUi({ refused: true });
      setUi({ refused: false });
      return setForm((f) => ({ ...f, trueRoles: assignRole(f.trueRoles, ui.armed, role) ?? f.trueRoles }));
    },
  }));
}

export function board(ctx) {
  const { form, ui, setForm, setUi } = ctx;
  const base = commonBoard(ctx);
  const { armed } = ui;
  const seats = armed ? { ...base.seats, [armed]: { ...base.seats[armed], armed: true } } : base.seats;
  const hero = armed && {
    key: "make-hero",
    label: form.heroSeat === armed ? FORM.roles.isHero : FORM.roles.makeHero,
    pressed: form.heroSeat === armed,
    onClick: () => setForm((f) => ({ ...f, heroSeat: armed })),
  };
  return {
    ...base, seats, prompt: prompt(form, ui), centre: armed ? [...cards(ctx), hero] : [],
    onSeat: (seat) => setUi({ armed: armed === seat ? null : seat, refused: false }),
  };
}

function roleRows({ form, ui, setUi }) {
  const mafia = form.trueRoles.mafia ?? [];
  const row = (key, label, seat) => protocolRow({
    key: `role-row-${key}`, mark: seat ?? "?", text: label, active: seat !== null && seat === ui.armed,
    onClick: () => setUi({ armed: seat, refused: false }),
  });
  return [
    row("sheriff", ROLE_LABEL.sheriff, form.trueRoles.sheriff),
    row("don", ROLE_LABEL.don, form.trueRoles.don),
    row("mafia-0", FORM.roles.mafia1, mafia[0] ?? null),
    row("mafia-1", FORM.roles.mafia2, mafia[1] ?? null),
  ];
}

function heroRows({ form, ui, setUi }) {
  const role = heroRole(form);
  const nodes = [protocolRow({
    key: "role-row-hero", mark: form.heroSeat ?? "?", text: FORM.roles.hero, value: role ? ROLE_LABEL[role] : "",
    active: form.heroSeat !== null && form.heroSeat === ui.armed,
    onClick: () => setUi({ armed: form.heroSeat, refused: false }),
  })];
  if (form.expectedRole && role && form.expectedRole !== role) {
    nodes.push(el("p", "notice-inline", format(FORM.roles.mismatch, {
      expected: ROLE_LABEL[form.expectedRole], actual: ROLE_LABEL[role],
    })));
  }
  return nodes;
}

export function panel(container, ctx) {
  container.append(
    el("p", "block-note", FORM.roles.note),
    fieldBox("trueRoles", ...roleRows(ctx)),
    fieldBox("heroSeat", ...heroRows(ctx)),
  );
}
