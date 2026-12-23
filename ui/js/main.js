import { apiGet, apiPost, issueText } from "./api.js";
import { createStrip } from "./board/strip.js";
import { createTable } from "./board/table.js";
import { button, el } from "./dom.js";
import { adoptForm, lostData, normalizeForm, settleForm } from "./form-sync.js";
import { focusField, highlight, presenceReport, renderWarnings } from "./form/warnings.js";
import { emptyForm, presenceIssues, setIn, toRequest } from "./model.js";
import { pollJob } from "./poll.js";
import { renderJob, showError, watchJob } from "./progress.js";
import { fingerprint, resultState } from "./result-state.js";
import { screenFor } from "./screens.js";
import { createHeader, createNext } from "./shell.js";
import { parseHash, stepForField, stepsFor, stepsWithGaps, toHash } from "./steps.js";
import { BOARD, SETTLE, UI, format } from "./strings.js";
import { byteLength, renderNotices, renderTextMode } from "./text-mode.js";

const DRAFT_KEY = "spotgen.form";
const SUBMITTED_KEY = "spotgen.submitted";

const view = {
  meta: null,
  form: emptyForm(),
  place: null,
  ui: { rolesOpen: true, textOpen: false, focusField: null, armed: null, mode: null, night: null, tag: null, refused: false },
  text: { role: "", text: "" },
  report: null,
  parsed: null,
  notice: "",
  busy: false,
  // вкладка «Результат»: состояние сервера и то, что живёт только на странице
  server: null,
  failure: null,
  feedbackDraft: "",
  askError: "",
  stepIssues: [],
};

// Постоянные узлы; создаются один раз в createShell.
const shell = {};
const byId = (id) => document.getElementById(id);

// --- состояние ---------------------------------------------------------------------------

function readStored(key) {
  try {
    const raw = sessionStorage.getItem(key);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

const storeDraft = () => sessionStorage.setItem(DRAFT_KEY, JSON.stringify(view.form));

function saveForm(form) {
  view.form = form;
  view.report = null;
  storeDraft();
  render();
}

// next — новая форма или функция от текущей: два обработчика одной панели не затирают друг друга.
function setForm(next) {
  view.notice = "";
  saveForm(normalizeForm(typeof next === "function" ? next(view.form) : next, view.meta));
}

// Набор текста: панель не перерисовывается, иначе пропали бы курсор и нажимаемая кнопка.
function setText(path, value) {
  view.form = setIn(view.form, path, value);
  storeDraft();
  shell.strip(allSteps(), view.place.step, stepsWithGaps(view.form));
}

// Дни, у которых изменился состав выбывших.
function changedDays(before, after) {
  const outcome = (form, day) => JSON.stringify(form.days.find((d) => d.day === day)?.eliminated ?? []);
  return before.days.map((d) => d.day).filter((day) => outcome(before, day) !== outcome(after, day));
}

function noticeText(before, after) {
  const lost = lostData(before, after);
  if (lost.length === 0) return "";
  const list = lost.map((item) => format(SETTLE[item.kind], {
    n: item.number, seats: item.seats?.join(", "), role: SETTLE.roles[item.role],
  })).join("; ");
  const days = changedDays(before, after);
  const head = days.length ? format(SETTLE.applied, { days: days.join(", ") }) : SETTLE.appliedOther;
  return `${head} ${format(SETTLE.removed, { list })}`;
}

// Применяет итоги к следующим дням; до этого правка одного блока не стирает другие.
function settle() {
  const next = settleForm(view.form, view.meta);
  view.notice = noticeText(view.form, next);
  if (JSON.stringify(next) === JSON.stringify(view.form)) render();  // замечания проверки остаются
  else saveForm(next);
}

function setView(changes) {
  Object.assign(view, changes);
  render();
}

function setUi(changes) {
  setView({ ui: { ...view.ui, ...changes } });
}

// --- результат ---------------------------------------------------------------------------

function resultData() {
  const stored = readStored(SUBMITTED_KEY)?.answer ?? null;
  const data = resultState(view.server ?? {}, {
    failure: view.failure, stored, current: fingerprint(toRequest(view.form)),
  });
  return {
    ...data, feedback: view.server?.feedback ?? {}, canRestart: Boolean(view.server?.analysis && view.server.runDir),
    askError: view.askError, stepIssues: view.stepIssues,
  };
}

const hasResult = () => resultState(view.server ?? {}, { failure: view.failure }).kind !== "hidden";
const allSteps = () => stepsFor(view.form, hasResult());

const resultHandlers = () => ({
  retry: () => runAnalyze(false),
  busy: view.busy,
  feedback: {
    start: () => feedbackStep("/api/feedback/start", {}),
    skip: () => feedbackStep("/api/feedback/skip", {}),
    send: (value) => feedbackStep("/api/feedback/answer", { value }),
    cancel: () => feedbackStep("/api/feedback/cancel", {}),
    draft: view.feedbackDraft,
    onDraft: (value) => { view.feedbackDraft = value; },
  },
});

// Запоминает неудачу анализа и связывает готовый ответ с отправленной формой.
function applyState(state) {
  view.server = state;
  const job = state.job;
  if (job?.kind !== "analyze") return;
  view.failure = job.status === "error" ? job.issues ?? [] : null;
  const stored = readStored(SUBMITTED_KEY);
  if (job.status === "done" && stored?.pending?.jobId === job.id) {
    sessionStorage.setItem(SUBMITTED_KEY, JSON.stringify({ answer: { runDir: state.runDir, fingerprint: stored.pending.fingerprint } }));
  }
}

// --- переходы ----------------------------------------------------------------------------

// Этап и вкладка живут только в адресе: лента, «Дальше», ссылка замечания и «Назад» идут одним путём.
function go(step, tab) {
  const found = allSteps().find((s) => s.id === step);
  const hash = toHash(step, tab ?? found?.tabs[0]);
  if (hash === window.location.hash) return render();
  window.location.hash = hash;
  return undefined;
}

// Уход с этапа — конец его правки: тогда итоги применяются к следующим дням.
function onHashChange() {
  const next = parseHash(window.location.hash, view.form, hasResult());
  const sameStep = next.step === view.place?.step;
  if (sameStep && next.tab === view.place.tab) return render();
  view.ui = { ...view.ui, armed: null, mode: null, night: null, tag: null, refused: false };
  return sameStep ? render() : settle();
}

function linkFor(field) {
  const place = stepForField(field, view.form);
  if (!place) return null;
  return () => {
    view.ui = { ...view.ui, focusField: field };
    go(place.step, place.tab);
  };
}

// --- отрисовка ---------------------------------------------------------------------------

function createShell() {
  shell.header = createHeader(byId("header"), {
    onText: () => setUi({ textOpen: !view.ui.textOpen }),
    onRoles: () => setUi({ rolesOpen: !view.ui.rolesOpen }),
    onClear: clearForm,
    onAnalyze: () => runAnalyze(false),
  });
  byId("strip").setAttribute("aria-label", BOARD.strip);
  shell.strip = createStrip(byId("strip"), (id) => go(id));
  shell.table = createTable(byId("table"));
  shell.next = createNext(byId("next"), (id) => go(id));
  renderTextMode(byId("text-panel"), view.text, view.meta, {
    onDraft: (patch) => { view.text = { ...view.text, ...patch }; },
    onParse: runParse,
  });
}

// Блоки с role="status" перерисовываются только при смене содержимого, иначе их зачитывают снова.
const shown = new Map();

function once(node, value, draw) {
  if (shown.get(node) === value) return;
  shown.set(node, value);
  draw(node, value);
}

function drawNotice(node, notice) {
  node.replaceChildren(...(notice ? [el("p", "block-note", notice)] : []));
  node.hidden = !notice;
}

function drawReport(node, report) {
  renderWarnings(node, report ?? {}, linkFor);
  if (report?.confirm) node.append(button(UI.actions.acceptWarnings, () => runAnalyze(true), "btn btn-primary", "act-accept"));
}

function renderTabsOf(step, tab) {
  const tabs = el("div", "subtabs");
  for (const id of step.tabs) {
    const node = button(BOARD.tabs[id], () => go(step.id, id), "subtab", `tab-${step.id}-${id}`);
    node.setAttribute("aria-pressed", String(id === tab));
    tabs.append(node);
  }
  return tabs;
}

function renderPanel(screen, ctx) {
  const panel = byId("panel");
  const body = el("div", "form-blocks");
  screen.panel(body, ctx);
  const head = ctx.step.tabs.length ? [renderTabsOf(ctx.step, ctx.tab)] : [];
  const foot = ctx.step.kind === "result" ? [] : [el("p", "block-note", UI.requiredNote)];
  panel.replaceChildren(...head, body, ...foot);
  highlight(panel, [...(view.report?.missing ?? []), ...(view.report?.errors ?? [])].map((i) => i.field));
}

function currentPlace() {
  const place = parseHash(window.location.hash, view.form, hasResult());
  const hash = toHash(place.step, place.tab);
  if (hash !== window.location.hash) window.history.replaceState(null, "", hash);
  return place;
}

function currentScreen() {
  const steps = allSteps();
  const index = steps.findIndex((s) => s.id === view.place.step);
  const step = steps[index];
  const ctx = {
    form: view.form, meta: view.meta, ui: view.ui, step, tab: view.place.tab, setForm, setText, setUi, go,
    result: step.kind === "result" ? { data: resultData(), handlers: resultHandlers() } : null,
  };
  return { steps, index, step, ctx, screen: screenFor(step, view.place.tab) };
}

// Шапка, лента и «Дальше»: их можно обновлять, пока автор печатает в панели.
function renderChrome({ steps, index, step }) {
  shell.header({ ...view.ui, busy: view.busy });
  const parse = byId("text-panel").querySelector('[data-key="text-parse"]');
  if (parse) parse.disabled = view.busy;
  shell.strip(steps, step.id, stepsWithGaps(view.form));
  shell.next(steps[index + 1] ?? null);
}

// Новый этап или вкладка читаются сверху; прокручивается панель или вся колонка.
function scrollToTop() {
  byId("panel").scrollTop = 0;
  byId("panel").parentElement.scrollTop = 0;
}

function render() {
  const key = document.activeElement?.dataset?.key;
  const previous = view.place;
  view.place = currentPlace();
  const current = currentScreen();
  byId("text-panel").hidden = !view.ui.textOpen;
  renderChrome(current);
  once(byId("parsed"), view.parsed, renderNotices);
  once(byId("settled"), view.notice, drawNotice);
  once(byId("report"), view.report, drawReport);
  shell.table(current.screen.board(current.ctx));
  renderPanel(current.screen, current.ctx);
  if (previous?.step !== view.place.step || previous.tab !== view.place.tab) scrollToTop();
  restoreFocus(key);
}

// Изменилась задача или состояние сервера: этапы не перерисовываются, только вкладка «Результат».
function paint() {
  if (view.place.step === "result" || window.location.hash === "#result") render();
  else renderChrome(currentScreen());
}

function paintTick(job) {
  view.server = { ...view.server, job };
  const holder = byId("panel").querySelector(".job-view");
  if (view.place.step === "result" && job.kind === "analyze" && holder) renderJob(holder, job);
  else paint();
}

// Переход по замечанию ставит фокус на поле; иначе фокус возвращается на тот же элемент панели.
function restoreFocus(key) {
  const panel = byId("panel");
  if (view.ui.focusField) {
    focusField(panel, view.ui.focusField);
    view.ui = { ...view.ui, focusField: null };
    return;
  }
  if (key && !document.activeElement?.dataset?.key) {
    panel.querySelector(`[data-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }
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

function serverFailure(issues) {
  return { missing: [], errors: issues.map((i) => ({ field: i.field ?? "form", message: issueText(i) })), warnings: [] };
}

async function refreshState() {
  const reply = await apiGet("/api/state");
  if (reply.ok) applyState(reply.data);
}

async function runAnalyze(acceptWarnings) {
  if (view.busy) return undefined;
  view.ui = { ...view.ui, textOpen: false };  // замечания и результат под панелью текста не видны
  settle();
  render();
  if (localGaps()) return undefined;
  const request = toRequest(view.form);
  const reply = await apiPost("/api/analyze", { form: request, acceptWarnings });
  if (!reply.ok) {
    if (!reply.check) return setView({ report: serverFailure(reply.issues) });
    const confirm = reply.issues?.[0]?.code === "WARNINGS_UNCONFIRMED";
    return setView({ report: { ...reportFrom(reply.check), confirm } });
  }
  const { job } = reply.data;
  const stored = readStored(SUBMITTED_KEY);
  sessionStorage.setItem(SUBMITTED_KEY, JSON.stringify({ ...stored, pending: { jobId: job.id, fingerprint: fingerprint(request) } }));
  applyState({ ...view.server, job });
  go("result");
  return followJob();
}

async function followJob() {
  view.busy = true;
  paint();
  const job = await pollJob(paintTick);
  view.busy = false;
  // связь потеряна: у такого снимка нет kind, состояние сервера неизвестно
  if (!job.kind) view.stepIssues = job.issues ?? [];
  await refreshState();
  paint();
  return job;
}

async function feedbackStep(path, body) {
  if (view.busy) return;
  view.stepIssues = [];
  view.askError = "";
  const reply = await apiPost(path, body);
  if (!reply.ok) view.stepIssues = reply.issues;
  else view.feedbackDraft = "";
  if (reply.ok && reply.data.job) {
    view.server = { ...view.server, job: reply.data.job };
    const job = await followJob();
    view.askError = job.result?.error ?? "";
    if (view.askError) view.feedbackDraft = body.value ?? "";
    paint();
    return;
  }
  await refreshState();
  paint();
}

const textProgress = () => byId("text-panel").querySelector(".text-progress");

// Разбор текста показывает свой ход в панели текста, а не на вкладке «Результат».
async function watchParse() {
  view.busy = true;
  paint();
  const job = await watchJob(textProgress());
  view.busy = false;
  await refreshState();
  paint();
  return job;
}

async function runParse() {
  const { role, text } = view.text;
  if (view.busy) return;
  if (!role || !text.trim() || byteLength(text) > view.meta.maxTextBytes) {
    showError(textProgress(), [{ code: "BAD_INPUT", message: !role ? "Выбери роль героя." : "Нужен текст в пределах лимита." }]);
    return;
  }
  const reply = await apiPost("/api/normalize", { text, role });
  if (!reply.ok) {
    showError(textProgress(), reply.issues);
    return;
  }
  const job = await watchParse();
  if (job.status === "done") applyParsed(job.result);
}

function applyParsed(result) {
  view.parsed = result;
  view.ui = { ...view.ui, textOpen: false };
  view.form = adoptForm(result.form, view.meta);
  settle();
  setView({ report: reportFrom(result.check) });
}

// --- старт -------------------------------------------------------------------------------

async function start() {
  document.title = `spotgen — ${UI.title}`;
  const meta = await apiGet("/api/meta");
  if (!meta.ok) {
    byId("panel").textContent = UI.serverErrors.NETWORK;
    return;
  }
  view.meta = meta.data;
  view.form = adoptForm(readStored(DRAFT_KEY) ?? emptyForm(), view.meta);
  await refreshState();
  createShell();
  window.addEventListener("hashchange", onHashChange);
  const running = view.server?.job?.status === "running" ? view.server.job.kind : null;
  view.busy = Boolean(running);
  if (running === "normalize") view.ui = { ...view.ui, textOpen: true };
  render();
  if (running === "normalize") await watchParse();
  else if (running) await followJob();
}

start();
