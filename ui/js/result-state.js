// Что показывает вкладка «Результат» по состоянию сервера: чистые функции без DOM.

const sorted = (value) => {
  if (Array.isArray(value)) return value.map(sorted);
  if (value === null || typeof value !== "object") return value;
  return Object.fromEntries(Object.keys(value).sort().map((key) => [key, sorted(value[key])]));
};

// Отпечаток тела запроса: порядок ключей не важен.
export const fingerprint = (request) => JSON.stringify(sorted(request));

// Ответ опознаётся по каталогу запуска: ответ из другой вкладки с этой формой не связать.
function originOf(state, stored, current) {
  if (!state.runDir || stored?.runDir !== state.runDir) return "unknown";
  return stored.fingerprint === current ? "current" : "changed";
}

/**
 * state — ответ /api/state; failure — замечания неудачного анализа из памяти страницы;
 * stored — {runDir, fingerprint} ответа; current — отпечаток текущей формы.
 */
export function resultState(state, { failure = null, stored = null, current = "" } = {}) {
  const job = state?.job ?? null;
  const analysis = state?.analysis ?? null;
  const feedback = state?.feedback ?? {};
  const analyzing = job?.kind === "analyze";
  const failed = analyzing ? (job.status === "error" ? job.issues ?? [] : null) : failure;
  let kind = "hidden";
  if (analyzing && job.status === "running") kind = "loading";
  else if (failed) kind = "error";
  else if (analysis || feedback.ask || feedback.outcome) kind = "ready";
  return {
    kind,
    answer: analysis,
    issues: kind === "error" ? failed : [],
    origin: analysis ? originOf(state, stored, current) : null,
    job: analyzing || (job?.kind === "feedback" && job.status !== "done") ? job : null,
  };
}
