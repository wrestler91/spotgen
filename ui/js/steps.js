// Этапы игры и переходы между ними: чистые функции без DOM и без location.
import { CHECK_ROLES, checkNights, presenceIssues, requiredNights, visibleDays } from "./model.js";
import { BOARD, format } from "./strings.js";

const step = (id, kind, number, label, tabs = []) => ({ id, kind, number, label, tabs });
const dayLabel = (n) => format(BOARD.steps.day, { n });
const nightLabel = (n) => format(BOARD.steps.night, { n });

function dayTabs(form, { day, full }) {
  const voting = full || form.decision.stage === "vote";
  return voting ? ["nominations", "speeches", "votes"] : ["nominations", "speeches"];
}

export function stepsFor(form, hasResult = false) {
  const days = new Map(visibleDays(form).map((d) => [d.day, d]));
  const nights = requiredNights(form);
  const steps = [
    step("roles", "roles", null, BOARD.steps.roles),
    step("question", "question", null, BOARD.steps.question),
    step("day-1", "first-day", 1, dayLabel(1), ["split", "speeches"]),
  ];
  for (const n of nights) {
    steps.push(step(`night-${n}`, "night", n, nightLabel(n)));
    const next = days.get(n + 1);
    if (next) {
      steps.push(step(`day-${next.day}`, "day", next.day, dayLabel(next.day), dayTabs(form, next)));
    }
  }
  if (form.decision?.period === "night") {
    const n = form.decision.number;
    steps.push(step(`night-${n}`, "decision-night", n, nightLabel(n)));
  }
  steps.push(step("notes", "notes", null, BOARD.steps.notes));
  return hasResult ? [...steps, step("result", "result", null, BOARD.steps.result)] : steps;
}

export function toHash(stepId, tab) {
  return tab ? `#${stepId}/${tab}` : `#${stepId}`;
}

// Этап или вкладка, которых больше нет, заменяются на существующие.
export function parseHash(hash, form, hasResult = false) {
  const [id, tab] = hash.replace(/^#/, "").split("/");
  const steps = stepsFor(form, hasResult);
  const found = steps.find((s) => s.id === id) ?? steps[0];
  return { step: found.id, tab: found.tabs.includes(tab) ? tab : found.tabs[0] ?? null };
}

const FIXED_FIELDS = Object.freeze({
  heroSeat: ["roles"], expectedRole: ["roles"], trueRoles: ["roles"],
  decision: ["question"], question: ["question"], topic: ["question"], criticalRound: ["question"],
  split: ["day-1", "split"], tableFacts: ["notes"], fouls: ["notes"],
});
const DAY_TABS = Object.freeze({
  nominations: "nominations", speeches: "speeches", votes: "votes", lift: "votes", eliminated: "votes",
});

function checksTarget(form, role) {
  const rows = form[`${role}Checks`] ?? [];
  const open = checkNights(form, role).find((n) => !rows.some((r) => r.night === n));
  return [`night-${open ?? 1}`];
}

function target(field, form) {
  if (Object.hasOwn(FIXED_FIELDS, field)) return FIXED_FIELDS[field];
  const role = CHECK_ROLES.find((r) => field === `${r}Checks`);
  if (role) return checksTarget(form, role);
  if (field === "agreement") {
    return form.decision?.period === "night" ? [`night-${form.decision.number}`] : ["notes"];
  }
  const day = /^days\.(\d+)(?:\.(\w+))?$/.exec(field);
  if (day) {
    const tab = DAY_TABS[day[2]] ?? (day[1] === "1" ? "split" : "nominations");
    return [`day-${day[1]}`, tab];
  }
  const night = /^nights\.(\d+)$/.exec(field);
  return night ? [`night-${night[1]}`] : null;
}

// Где исправлять поле; null — у поля нет своего этапа или этапа сейчас нет.
export function stepForField(field, form) {
  const [id, tab] = target(field, form) ?? [];
  const found = stepsFor(form).find((s) => s.id === id);
  if (!found || (tab && !found.tabs.includes(tab))) return null;
  return { step: found.id, tab: tab ?? found.tabs[0] ?? null };
}

export function stepsWithGaps(form) {
  const places = presenceIssues(form).map((issue) => stepForField(issue.field, form));
  return new Set(places.filter(Boolean).map((place) => place.step));
}
