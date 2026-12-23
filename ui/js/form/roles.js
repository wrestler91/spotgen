import { block, el, labelled, seatSelect } from "../dom.js";
import { SEATS, heroRole } from "../model.js";
import { FORM, ROLE_LABEL } from "../strings.js";

function mafiaSlots(form) {
  const mafia = form.trueRoles.mafia ?? [];
  return [mafia[0] ?? null, mafia[1] ?? null];
}

export function render(container, form, meta, onChange) {
  const set = block(FORM.roles.legend, "trueRoles", { required: true, note: FORM.roles.note });
  const grid = el("div", "seat-grid");
  const setRole = (key, seat) => onChange({ ...form, trueRoles: { ...form.trueRoles, [key]: seat } });
  const setMafia = (index, seat) => {
    const slots = mafiaSlots(form);
    slots[index] = seat;
    setRole("mafia", slots.filter((s) => s !== null));
  };
  const hero = labelled(FORM.roles.hero, seatSelect(SEATS, form.heroSeat, FORM.roles.pick,
    (seat) => onChange({ ...form, heroSeat: seat }), "heroSeat"), { required: true });
  hero.dataset.field = "heroSeat";
  const slots = mafiaSlots(form);
  grid.append(
    hero,
    labelled(FORM.roles.sheriff, seatSelect(SEATS, form.trueRoles.sheriff, FORM.roles.pick, (s) => setRole("sheriff", s), "role-sheriff"), { required: true }),
    labelled(FORM.roles.don, seatSelect(SEATS, form.trueRoles.don, FORM.roles.pick, (s) => setRole("don", s), "role-don"), { required: true }),
    labelled(FORM.roles.mafia1, seatSelect(SEATS, slots[0], FORM.roles.pick, (s) => setMafia(0, s), "role-mafia-0"), { required: true }),
    labelled(FORM.roles.mafia2, seatSelect(SEATS, slots[1], FORM.roles.pick, (s) => setMafia(1, s), "role-mafia-1"), { required: true }),
  );
  set.append(grid, heroLine(form));
  container.append(set);
}

function heroLine(form) {
  const role = heroRole(form);
  const line = el("p", "hero-role");
  line.append(el("span", "", FORM.roles.heroRole), el("strong", `role-tag role-${role}`, role ? ROLE_LABEL[role] : "—"));
  if (form.expectedRole && role && form.expectedRole !== role) {
    const notice = FORM.roles.mismatch
      .replace("{expected}", ROLE_LABEL[form.expectedRole]).replace("{actual}", ROLE_LABEL[role]);
    line.append(el("span", "notice-inline", notice));
  }
  return line;
}
