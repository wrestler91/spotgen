// Что показывает каждый этап: доска и блоки панели протокола.
import { commonBoard } from "./board/common.js";
import * as ballots from "./form/ballots.js";
import * as night from "./form/night.js";
import * as nominations from "./form/nominations.js";
import * as notes from "./form/notes.js";
import * as question from "./form/question.js";
import * as roles from "./form/roles.js";
import * as speeches from "./form/speeches.js";
import * as split from "./form/split.js";
import { renderResult } from "./result.js";

// Стол показывает момент решения, только для чтения.
const result = Object.freeze({
  board: commonBoard,
  panel: (container, { result: { data, handlers } }) => renderResult(container, data, handlers),
});

const TABS = Object.freeze({ split, speeches, nominations, votes: ballots });
const STEPS = Object.freeze({ roles, question, night, "decision-night": night, notes, result });

export function screenFor(step, tab) {
  return STEPS[step.kind] ?? TABS[tab];
}
