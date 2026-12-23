import { apiGet, apiPost, issueText } from "./api.js";
import { button, el } from "./dom.js";
import * as extra from "./form/extra.js";
import * as checks from "./form/checks.js";
import * as decision from "./form/decision.js";
import * as log from "./form/log.js";
import * as roles from "./form/roles.js";
import { highlight, presenceReport, renderWarnings } from "./form/warnings.js";
import { hideAnswer, renderAnswer } from "./answer.js";
import { renderAsk, renderOutcome, renderStart, runStep } from "./feedback.js";
import { emptyForm, normalizeForm, presenceIssues, toRequest } from "./model.js";
import { showError, watchJob } from "./progress.js";
import { UI } from "./strings.js";
import { byteLength, renderNotices, renderTextMode } from "./text-mode.js";

const DRAFT_KEY = "spotgen.form";
const BLOCKS = [roles, log, checks, decision, extra];

const view = {
  meta: null,
  form: emptyForm(),
  mode: "form",
  text: { role: "", text: "" },
  report: null,
  parsed: null,
  busy: false,
};

const panel = () => document.getElementById("input");

// --- состояние ---------------------------------------------------------------------------

function loadDraft() {
  try {
    const raw = sessionStorage.getItem(DRAFT_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function setForm(next) {
  view.form = normalizeForm(next, view.meta);
  view.report = null;
  sessionStorage.setItem(DRAFT_KEY, JSON.stringify(view.form));
  render();
}

function setView(changes) {
  Object.assign(view, changes);
  render();
}

// --- отрисовка ---------------------------------------------------------------------------

function renderTabs() {
  const tabs = el("div", "tabs");
  tabs.setAttribute("role", "tablist");
  for (const [mode, label] of Object.entries(UI.modes)) {
    const tab = button(label, () => setView({ mode }), "tab", `tab-${mode}`);
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", String(view.mode === mode));
    tabs.append(tab);
  }
  return tabs;
}

function renderActions() {
  const row = el("div", "actions");
  row.append(
    button(UI.actions.check, () => runCheck(), "btn", "act-check"),
    button(UI.actions.analyze, () => runAnalyze(false), "btn btn-primary", "act-analyze"),
    button(UI.actions.clearDraft, clearForm, "btn btn-quiet", "act-clear"),
  );
  for (const node of row.querySelectorAll("button")) node.disabled = view.busy;
  return row;
}

function renderForm() {
  const wrap = el("div", "form-blocks");
  for (const block of BLOCKS) block.render(wrap, view.form, view.meta, setForm);
  return wrap;
}

function render() {
  const key = document.activeElement?.dataset?.key;
  const root = panel();
  const warnings = el("div", "warnings");
  warnings.setAttribute("role", "status");
  const notices = el("div", "notices");
  renderNotices(notices, view.parsed);
  renderWarnings(warnings, view.report ?? {});
  const body = view.mode === "text" ? textBody() : [notices, warnings, renderForm()];
  const actions = view.mode === "form" ? [renderActions()] : [];
  root.replaceChildren(el("h2", "panel-title", UI.title), el("p", "block-note", UI.requiredNote), renderTabs(), ...body, ...actions);
  root.querySelector(".panel-title").id = "input-heading";
  if (view.mode === "form") highlight(root, [...(view.report?.missing ?? []), ...(view.report?.errors ?? [])].map((i) => i.field));
  if (key) root.querySelector(`[data-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
}

function textBody() {
  const holder = el("div", "text-holder");
  renderTextMode(holder, view.text, view.meta, {
    onDraft: (patch) => { view.text = { ...view.text, ...patch }; },
    onParse: runParse,
  });
  return [holder];
}

// --- действия ----------------------------------------------------------------------------

function clearForm() {
  if (!window.confirm(UI.confirmClear)) return;
  view.parsed = null;
  setForm(emptyForm());
}

function reportFrom(check) {
  return { missing: check.missing, errors: check.errors, warnings: check.warnings };
}

function localGaps() {
  const issues = presenceIssues(view.form);
  if (issues.length === 0) return false;
  setView({ report: presenceReport(issues) });
  return true;
}

async function runCheck() {
  if (localGaps()) return;
  const reply = await apiPost("/api/form/check", { form: toRequest(view.form) });
  if (!reply.ok) return setView({ report: serverFailure(reply.issues) });
  const check = reply.data;
  setView({ report: check.ok && check.warnings.length === 0 ? { ok: true } : reportFrom(check) });
}

function serverFailure(issues) {
  return { missing: [], errors: issues.map((i) => ({ field: i.field ?? "form", message: issueText(i) })), warnings: [] };
}

async function runAnalyze(acceptWarnings) {
  if (localGaps()) return;
  const reply = await apiPost("/api/analyze", { form: toRequest(view.form), acceptWarnings });
  if (reply.ok) return followJob();
  const check = reply.check;
  if (check) {
    setView({ report: reportFrom(check) });
    if (reply.issues?.[0]?.code === "WARNINGS_UNCONFIRMED") offerWarnings();
    return undefined;
  }
  return showError(document.getElementById("progress"), reply.issues);
}

function offerWarnings() {
  const box = panel().querySelector(".warnings");
  box.append(button(UI.actions.acceptWarnings, () => runAnalyze(true), "btn btn-primary", "act-accept"));
}

async function followJob() {
  setView({ busy: true });
  await watchJob(document.getElementById("progress"));
  setView({ busy: false });
  await refreshOutput();
}

async function runParse() {
  const { role, text } = view.text;
  if (!role || !text.trim() || byteLength(text) > view.meta.maxTextBytes) {
    return showError(document.getElementById("progress"), [{ code: "BAD_INPUT", message: !role ? "Выбери роль героя." : "Нужен текст в пределах лимита." }]);
  }
  const reply = await apiPost("/api/normalize", { text, role });
  if (!reply.ok) return showError(document.getElementById("progress"), reply.issues);
  setView({ busy: true });
  const job = await watchJob(document.getElementById("progress"));
  setView({ busy: false });
  if (job.status === "done") applyParsed(job.result);
  return undefined;
}

function applyParsed(result) {
  view.parsed = result;
  view.mode = "form";
  setForm(result.form);
  view.report = reportFrom(result.check);
  render();
}

// --- ответ и отзыв -----------------------------------------------------------------------

const progressPanel = () => document.getElementById("progress");

function applyOutput(state, error = "") {
  const answer = document.getElementById("answer");
  const panel = document.getElementById("feedback");
  if (state.analysis) renderAnswer(answer, state.analysis);
  else hideAnswer(answer);
  const { ask, outcome } = state.feedback;
  const handlers = { start: startFeedback, skip: skipFeedback, send: sendAnswer, cancel: cancelFeedback };
  if (ask) renderAsk(panel, ask, error, handlers);
  else if (outcome) renderOutcome(panel, outcome, state.runDir !== null, handlers);
  else renderStart(panel, Boolean(state.analysis && state.runDir), handlers);
}

async function refreshOutput(error = "") {
  const reply = await apiGet("/api/state");
  if (reply.ok) applyOutput(reply.data, error);
}

async function feedbackStep(path, body) {
  const result = await runStep(path, body, progressPanel());
  await refreshOutput(result?.error ?? "");
}

const startFeedback = () => feedbackStep("/api/feedback/start", {});
const sendAnswer = (value) => feedbackStep("/api/feedback/answer", { value });
const cancelFeedback = () => feedbackStep("/api/feedback/cancel", {});
const skipFeedback = () => feedbackStep("/api/feedback/skip", {});

// --- старт -------------------------------------------------------------------------------

async function start() {
  document.title = `spotgen — ${UI.title}`;
  const meta = await apiGet("/api/meta");
  if (!meta.ok) {
    panel().textContent = UI.serverErrors.NETWORK;
    return;
  }
  view.meta = meta.data;
  view.form = normalizeForm(loadDraft() ?? emptyForm(), view.meta);
  render();
  const state = await apiGet("/api/state");
  if (state.ok && state.data.job?.status === "running") await followJob();
  else await refreshOutput();
}

start();
