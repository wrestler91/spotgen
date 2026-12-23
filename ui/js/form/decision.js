import { block, checkbox, el, labelled, select, textArea, textInput } from "../dom.js";
import { SEATS, heroRole, questionTypes, topicsFor } from "../model.js";
import { FORM } from "../strings.js";

const MAX_NUMBER = 10;
const DAY_STAGES = ["speeches", "nomination", "vote"];

const optionsOf = (values, labels) => values.map((v) => ({ value: v, label: labels[v] ?? String(v) }));
const numbers = (from) => Array.from({ length: MAX_NUMBER - from + 1 }, (_, i) => ({ value: from + i, label: String(from + i) }));

function periodRow(form, onChange) {
  const decision = form.decision ?? { period: "", number: "", stage: "" };
  const row = el("div", "row");
  const periods = [{ value: "", label: "—" }, { value: "day", label: FORM.decision.day }, { value: "night", label: FORM.decision.night }];
  const set = (next) => onChange({ ...form, decision: next });
  row.append(
    labelled(FORM.decision.period, select(periods, decision.period, (period) => {
      if (period === "") return set(null);
      set(period === "day" ? { period, number: 2, stage: "speeches" } : { period, number: 1, stage: "night" });
    }, "decision-period"), { required: true }),
  );
  if (decision.period) {
    const from = decision.period === "day" ? 2 : 1;
    row.append(labelled(FORM.decision.number, select(numbers(from), decision.number, (n) => set({ ...decision, number: Number(n) }), "decision-number")));
    if (decision.period === "day") {
      row.append(labelled(FORM.decision.stage, select(optionsOf(DAY_STAGES, FORM.decision.stages), decision.stage, (stage) => set({ ...decision, stage }), "decision-stage")));
    }
  }
  return row;
}

function questionRow(form, meta, onChange) {
  const role = heroRole(form);
  const types = questionTypes(meta, role, form.decision);
  const row = el("div", "row row-wide");
  if (types.length === 0) {
    row.append(el("p", "block-note", FORM.decision.chooseFirst));
    return row;
  }
  const question = form.question ?? { type: types[0], text: "" };
  const defaults = Object.values(meta.questionDefaults);
  const setType = (type) => {
    const replace = !question.text || defaults.includes(question.text);
    onChange({ ...form, question: { ...question, type, text: replace ? meta.questionDefaults[type] : question.text } });
  };
  row.append(
    labelled(FORM.decision.questionType, select(optionsOf(types, FORM.decision.questionTypes), question.type, setType, "question-type"), { required: true }),
    labelled(FORM.decision.questionText, textInput(question.text, meta.questionDefaults[question.type] ?? "", (text) => onChange({ ...form, question: { ...question, type: question.type, text } }), "question-text"), { required: true }),
  );
  return row;
}

function topicRow(form, meta, onChange) {
  const topics = topicsFor(meta, heroRole(form));
  const options = [{ value: "", label: FORM.decision.topicPick }, ...topics.map((t) => ({ value: t.slug, label: `${t.title} (${t.slug})` }))];
  const wrap = labelled(FORM.decision.topic, select(options, form.topic, (slug) => onChange({ ...form, topic: slug || null }), "topic"), { required: true });
  wrap.dataset.field = "topic";
  return wrap;
}

function optionalPart(form, meta, onChange) {
  const part = el("div", "part part-optional");
  const question = form.question;
  if (question) {
    part.append(labelled(FORM.decision.hint, textArea(question.hint, FORM.decision.hintPlaceholder,
      (hint) => onChange({ ...form, question: { ...question, hint } }), "question-hint")));
    const seats = el("div", "voter-grid");
    for (const seat of SEATS) {
      const focus = question.focusSeats ?? [];
      seats.append(checkbox(String(seat), focus.includes(seat), (on) => {
        const next = on ? [...focus, seat].sort((a, b) => a - b) : focus.filter((s) => s !== seat);
        onChange({ ...form, question: { ...question, focusSeats: next } });
      }, `focus-${seat}`));
    }
    part.append(labelled(FORM.decision.focusSeats, seats));
  }
  part.append(checkbox(FORM.decision.criticalRound, form.criticalRound === true,
    (on) => onChange({ ...form, criticalRound: on ? true : null }), "critical-round"));
  return part;
}

export function render(container, form, meta, onChange) {
  const set = block(FORM.decision.legend, "decision", { required: true });
  const question = el("div", "part");
  question.dataset.field = "question";
  question.append(questionRow(form, meta, onChange));
  set.append(periodRow(form, onChange), question, topicRow(form, meta, onChange), optionalPart(form, meta, onChange));
  container.append(set);
}
