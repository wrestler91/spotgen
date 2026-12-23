import { block, el, select } from "../dom.js";
import { SEATS, checkNights, heroRole } from "../model.js";
import { FORM } from "../strings.js";

const NONE = "none";
const RESULTS = {
  sheriff: [["red", "red"], ["black", "black"]],
  don: [["sheriff", "sheriff"], ["notSheriff", "notSheriff"]],
};
const DEFAULT_RESULT = { sheriff: "red", don: "notSheriff" };

function seatValue(row) {
  if (!row) return "";
  return row.seat === null ? NONE : row.seat;
}

function nextRows(rows, night, raw, role, previous) {
  const others = rows.filter((r) => r.night !== night);
  if (raw === "") return others;
  const seat = raw === NONE ? null : Number(raw);
  const result = previous?.result ?? DEFAULT_RESULT[role];
  return [...others, { night, seat, result }].sort((a, b) => a.night - b.night);
}

function checkRow(form, role, night, onChange) {
  const key = `${role}Checks`;
  const rows = form[key] ?? [];
  const row = rows.find((r) => r.night === night);
  const holder = form.trueRoles[role];
  const apply = (next) => onChange({ ...form, [key]: next });
  const seatOptions = [
    { value: "", label: FORM.checks.notEntered }, { value: NONE, label: FORM.checks.none },
    ...SEATS.filter((s) => s !== holder).map((s) => ({ value: s, label: String(s) })),
  ];
  const line = el("div", "row");
  line.append(
    el("span", "row-label", FORM.checks.night.replace("{n}", night)),
    select(seatOptions, seatValue(row), (raw) => apply(nextRows(rows, night, raw, role, row)), `${key}-${night}-seat`),
  );
  if (row && row.seat !== null) {
    const results = RESULTS[role].map(([value, id]) => ({ value, label: FORM.checks.results[id] }));
    line.append(select(results, row.result, (result) => apply(rows.map((r) => (r.night === night ? { ...r, result } : r))), `${key}-${night}-result`));
  }
  return line;
}

function roleBlock(form, role, onChange) {
  const set = block(FORM.checks.legend[role], `${role}Checks`, { required: true, note: FORM.checks.note });
  if (form.trueRoles[role] === null) {
    set.append(el("p", "block-note", FORM.checks.noHolder));
    return set;
  }
  const nights = checkNights(form, role);
  if (nights.length === 0) set.append(el("p", "block-note", FORM.checks.empty));
  for (const night of nights) set.append(checkRow(form, role, night, onChange));
  return set;
}

export function render(container, form, meta, onChange) {
  const hero = heroRole(form);
  const order = hero === "don" ? ["don", "sheriff"] : ["sheriff", "don"];  // блок героя первым
  for (const role of order) container.append(roleBlock(form, role, onChange));
}
