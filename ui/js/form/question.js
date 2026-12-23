// Этап «Вопрос»: когда останавливается игра, что решает герой и на кого смотрит вопрос.
import { commonBoard } from "../board/common.js";
import { checkbox, el, labelled, select, textArea, textInput } from "../dom.js";
import { decisionMoment, heroRole, questionTypes, topicsFor, viewOfDay } from "../model.js";
import { FORM, format } from "../strings.js";
import { chips, fieldBox } from "./rows.js";

const MAX_NUMBER = 10;
const FIRST_NUMBER = Object.freeze({ day: 2, night: 1 });
const DAY_STAGES = ["speeches", "nomination", "vote"];

const toggled = (seats, seat) => (seats.includes(seat) ? seats.filter((s) => s !== seat) : [...seats, seat].sort((a, b) => a - b));

export function board(ctx) {
  const { form, setForm } = ctx;
  const base = commonBoard(ctx);
  const focus = form.question?.focusSeats ?? [];
  // выбывшее место в фокусе остаётся нажимаемым, чтобы его можно было снять
  const seats = Object.fromEntries(Object.entries(base.seats).map(([n, seat]) => (
    focus.includes(Number(n)) ? [n, { ...seat, selected: true, gone: false }] : [n, seat])));
  const onSeat = form.question && ((seat) => setForm((f) => ({
    ...f, question: { ...f.question, focusSeats: toggled(f.question.focusSeats ?? [], seat) },
  })));
  const prompt = !form.question ? FORM.decision.chooseFirst
    : focus.length ? format(FORM.decision.focused, { seats: focus.join(", ") }) : FORM.decision.focusPrompt;
  return { ...base, seats, prompt, onSeat: onSeat || null };
}

function initialDecision(period) {
  return { period, number: FIRST_NUMBER[period], stage: period === "day" ? "speeches" : "night" };
}

function momentPart({ form, setForm }) {
  const decision = form.decision;
  const set = (next) => setForm((f) => ({ ...f, decision: next }));
  const periods = [{ value: "day", label: FORM.decision.day }];
  if (heroRole(form) !== "peaceful" || decision?.period === "night") {
    periods.push({ value: "night", label: FORM.decision.night });
  }
  const nodes = [el("span", "field-caption", FORM.decision.period),
    chips(periods, decision?.period, (p) => p !== decision?.period && set(initialDecision(p)), "decision-period")];
  if (decision) {
    const from = FIRST_NUMBER[decision.period];
    const numbers = Array.from({ length: MAX_NUMBER - from + 1 }, (_, i) => ({ value: from + i, label: String(from + i) }));
    nodes.push(labelled(FORM.decision.number,
      select(numbers, decision.number, (n) => set({ ...decision, number: Number(n) }), "decision-number")));
    if (decision.period === "day") {
      const stages = DAY_STAGES.map((s) => ({ value: s, label: FORM.decision.stages[s] }));
      nodes.push(el("span", "field-caption", FORM.decision.stage),
        chips(stages, decision.stage, (stage) => set({ ...decision, stage }), "decision-stage"));
    }
  }
  return fieldBox("decision", ...nodes);
}

// Договорённость этой ночи об отстреле: её номер обязан быть в подсказке.
function agreedTarget(form) {
  if (form.question?.type !== "shoot") return null;
  return (form.agreement ?? []).find((a) => a.night === form.decision?.number)?.seat ?? null;
}

function questionPart({ form, meta, setForm, setText }) {
  const moment = decisionMoment(form);
  const types = questionTypes(meta, heroRole(form), form.decision, moment);
  const question = form.question;
  if (types.length === 0 || !question) {
    return fieldBox("question", el("p", "block-note", FORM.decision.chooseFirst));
  }
  const labels = moment === "lift" ? { free: FORM.decision.liftType } : FORM.decision.questionTypes;
  const defaults = Object.values(meta.questionDefaults);
  const setType = (type) => setForm((f) => {
    const replace = !f.question.text || defaults.includes(f.question.text);
    return { ...f, question: { ...f.question, type, text: replace ? meta.questionDefaults[type] : f.question.text } };
  });
  const nodes = [el("span", "field-caption", FORM.decision.questionType),
    chips(types.map((t) => ({ value: t, label: labels[t] })), question.type, setType, "question-type")];
  if (moment === "revote") {
    const seats = viewOfDay(form, form.decision.number).chain.tied.join(", ");
    nodes.push(el("p", "block-note", format(FORM.decision.revote, { seats })));
  }
  const agreed = agreedTarget(form);
  nodes.push(
    labelled(FORM.decision.questionText, textInput(question.text, meta.questionDefaults[question.type] ?? "",
      (text) => setText(["question", "text"], text), "question-text"), { required: true }),
    labelled(FORM.decision.hint, textArea(question.hint, FORM.decision.hintPlaceholder,
      (hint) => setText(["question", "hint"], hint), "question-hint"),
    { required: agreed !== null, hint: agreed === null ? "" : format(FORM.decision.agreed, { seat: agreed }) }),
  );
  return fieldBox("question", ...nodes);
}

function topicPart({ form, meta, setForm }) {
  const topics = topicsFor(meta, heroRole(form));
  const options = [{ value: "", label: FORM.decision.topicPick }, ...topics.map((t) => ({ value: t.slug, label: `${t.title} (${t.slug})` }))];
  const control = select(options, form.topic, (slug) => setForm((f) => ({ ...f, topic: slug || null })), "topic");
  return fieldBox("topic", labelled(FORM.decision.topic, control, { required: true }));
}

export function panel(container, ctx) {
  container.append(
    momentPart(ctx), questionPart(ctx), topicPart(ctx),
    checkbox(FORM.decision.criticalRound, ctx.form.criticalRound === true,
      (on) => ctx.setForm((f) => ({ ...f, criticalRound: on ? true : null })), "critical-round"),
  );
}
