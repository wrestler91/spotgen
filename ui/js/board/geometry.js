// Геометрия стола в координатах 0–100: ведущий снизу, номера идут от него по часовой стрелке.
const CENTRE = 50;
const START_RADIUS = 34;
const END_RADIUS = 33.4;
const MIN_BEND = 24;
const HEAD_LENGTH = 2.4;
const HEAD_ANGLE = 0.5;

export function seatPoint(n, radius) {
  const angle = ((90 + (n * 360) / 11) * Math.PI) / 180;
  return { x: CENTRE + radius * Math.cos(angle), y: CENTRE + radius * Math.sin(angle) };
}

const fixed = ({ x, y }) => `${x.toFixed(2)} ${y.toFixed(2)}`;

// Точка изгиба: короткая дуга к центру, а стрелка через весь стол обходит центр стороной.
function bend(start, end) {
  const mx = (start.x + end.x) / 2 - CENTRE;
  const my = (start.y + end.y) / 2 - CENTRE;
  const length = Math.hypot(mx, my);
  if (length >= MIN_BEND) return { x: CENTRE + mx * 0.85, y: CENTRE + my * 0.85 };
  const ux = length > 2 ? mx / length : -(end.y - start.y) / 67;
  const uy = length > 2 ? my / length : (end.x - start.x) / 67;
  return { x: CENTRE + 48 * ux - mx, y: CENTRE + 48 * uy - my };
}

const LANE_GAP = 7;

// Несколько связей одной пары расходятся дугами; нормаль общая для обоих направлений.
function shift(control, from, to, lane) {
  if (!lane) return control;
  const a = seatPoint(Math.min(from, to), START_RADIUS);
  const b = seatPoint(Math.max(from, to), START_RADIUS);
  const length = Math.hypot(b.x - a.x, b.y - a.y);
  return { x: control.x - ((b.y - a.y) / length) * LANE_GAP * lane, y: control.y + ((b.x - a.x) / length) * LANE_GAP * lane };
}

// Древко и наконечник отдельно: штрих не должен рвать наконечник.
export function arrowPath(from, to, lane = 0) {
  if (from === to) return { shaft: "", head: "" };
  const start = seatPoint(from, START_RADIUS);
  const end = seatPoint(to, END_RADIUS);
  const control = shift(bend(start, end), from, to, lane);
  const angle = Math.atan2(end.y - control.y, end.x - control.x);
  const wing = (turn) => fixed({
    x: end.x - HEAD_LENGTH * Math.cos(angle + turn), y: end.y - HEAD_LENGTH * Math.sin(angle + turn),
  });
  return { shaft: `M${fixed(start)}Q${fixed(control)} ${fixed(end)}`, head: `M${wing(HEAD_ANGLE)}L${fixed(end)}L${wing(-HEAD_ANGLE)}` };
}
