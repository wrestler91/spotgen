// Доска только для чтения: роли, выбывшие к моменту этапа и отметки этого этапа.
import { CHECK_ROLES, SEATS, heroRole, liftedSeats, nominees, viewOfDay } from "../model.js";
import { BOARD, format, plural } from "../strings.js";
import { isCast } from "../voting.js";

const BLACK_ROLES = ["don", "mafia"];

export function roleOf(form, seat) {
  return heroRole({ ...form, heroSeat: seat });
}

// Момент, на который показывается стол; null — все на местах.
function momentOf(step, form) {
  if (step.kind === "first-day" || step.kind === "day") return { period: "day", number: step.number };
  if (step.kind === "night" || step.kind === "decision-night") return { period: "night", number: step.number };
  return step.kind === "question" || step.kind === "result" ? form.decision : null;
}

// Кто выбыл раньше момента: место -> {kind, n} по первому уходу. Правила те же, что у aliveAtDay/Night.
export function goneBefore(form, moment) {
  const gone = new Map();
  if (!moment) return gone;
  const { period, number } = moment;
  const events = [];
  if (period === "night" || number > 1) {
    events.push(...liftedSeats(form).map((seat) => ({ seat, kind: "lifted", n: 1, stamp: 2 })));
  }
  for (const night of form.nights ?? []) {
    if (night.outcome === "killed" && night.night < number) {
      events.push({ seat: night.seat, kind: "killed", n: night.night, stamp: night.night * 2 + 1 });
    }
  }
  for (const day of form.days ?? []) {
    if (day.day < number || (period === "night" && day.day === number)) {
      events.push(...(day.eliminated ?? []).map((e) => ({ seat: e.seat, kind: e.how, n: day.day, stamp: day.day * 2 })));
    }
  }
  for (const { seat, kind, n } of events.sort((a, b) => a.stamp - b.stamp)) {
    if (seat !== null && !gone.has(seat)) gone.set(seat, { kind, n });
  }
  return gone;
}

const counted = (counts, forms) => [...counts].map(([seat, n]) => [seat, plural(n, forms), String(n)]);

const count = (seats) => seats.reduce((map, seat) => map.set(seat, (map.get(seat) ?? 0) + 1), new Map());

function voteBadges(form, number) {
  const cast = viewOfDay(form, number).rounds.filter(isCast).at(-1) ?? [];
  const counts = new Map(cast.map((b) => [b.target, b.voters.length]));
  return counted(counts, BOARD.badges.votes);
}

function dayBadges(form, number, tab) {
  if (tab === "speeches") {
    const speakers = (form.speechTags ?? []).filter((t) => t.day === number).map((t) => t.speaker);
    return counted(count(speakers), BOARD.badges.tags);
  }
  if (tab === "split") {
    const { partner } = form.split ?? {};
    return partner ? [1, partner].map((seat) => [seat, BOARD.badges.split, "П"]) : [];
  }
  if (tab === "votes") return voteBadges(form, number);
  const day = (form.days ?? []).find((d) => d.day === number);
  return nominees(day).map((seat) => [seat, BOARD.badges.nominated, "В"]);
}

function nightBadges(form, number) {
  const checks = CHECK_ROLES.flatMap((role) => (form[`${role}Checks`] ?? [])
    .filter((row) => row.night === number && row.seat !== null)
    .map((row) => [row.seat, BOARD.badges.checks[row.result], "?"]));
  const night = (form.nights ?? []).find((n) => n.night === number);
  const killed = night?.outcome === "killed" && night.seat !== null ? [[night.seat, BOARD.badges.killed, "✕"]] : [];
  return [...checks, ...killed];
}

// Список [место, отметка, короткая отметка].
function badgesOf(form, step, tab) {
  if (step.kind === "day" || step.kind === "first-day") return dayBadges(form, step.number, tab);
  if (step.kind === "night" || step.kind === "decision-night") return nightBadges(form, step.number);
  if (step.kind === "question") return (form.question?.focusSeats ?? []).map((seat) => [seat, BOARD.badges.focus, "Ф"]);
  if (step.kind !== "notes") return [];
  const fouls = new Map(Object.entries(form.fouls ?? {}).filter(([, n]) => n > 0).map(([seat, n]) => [Number(seat), n]));
  return counted(fouls, BOARD.badges.fouls);
}

// Несколько отметок одного места (проверка дона и шерифа, убит) не должны затирать друг друга.
function mergeBadges(list) {
  return list.reduce((map, [seat, badge, short]) => {
    const prev = map.get(seat);
    return map.set(seat, prev ? [seat, `${prev[1]}, ${badge}`, `${prev[2]}${short}`] : [seat, badge, short]);
  }, new Map());
}

// Пока не названы все особые роли, про остальные места ничего не известно.
function knownRole(form, seat) {
  const { sheriff, don, mafia } = form.trueRoles;
  if (sheriff === seat) return "sheriff";
  if (don === seat) return "don";
  if (mafia?.includes(seat)) return "mafia";
  return sheriff !== null && don !== null && mafia?.length === 2 ? "peaceful" : null;
}

function seatView(form, seat, { rolesOpen, gone, badge }) {
  const role = rolesOpen ? knownRole(form, seat) : null;
  const hero = form.heroSeat === seat;
  const out = gone && {
    caption: format(BOARD.gone[gone.kind].short, { n: gone.n }),
    reason: format(BOARD.gone[gone.kind].long, { n: gone.n }),
  };
  const present = hero ? BOARD.hero : role ? BOARD.roleWords[role] : "";
  return {
    caption: out ? out.caption : present,
    reason: out ? out.reason : "",
    gone: Boolean(gone),
    hero,
    card: role ? (BLACK_ROLES.includes(role) ? "black" : "red") : "hidden",
    icon: role && role !== "peaceful" ? role : null,
    badge: badge?.[1] ?? "",
    badgeShort: badge?.[2] ?? "",
  };
}

export function commonBoard({ form, ui, step, tab }) {
  const gone = goneBefore(form, momentOf(step, form));
  const badges = mergeBadges(badgesOf(form, step, tab));
  const seats = Object.fromEntries(SEATS.map((n) => [n, seatView(form, n, { rolesOpen: ui.rolesOpen, gone: gone.get(n), badge: badges.get(n) })]));
  const night = step.kind === "night" || step.kind === "decision-night";
  return {
    room: night ? "night" : "day", title: step.label, prompt: "",
    centre: [], arrows: [], seats, onSeat: null,
  };
}
