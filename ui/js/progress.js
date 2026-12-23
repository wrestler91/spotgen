import { el } from "./dom.js";
import { issueText } from "./api.js";
import { pollJob } from "./poll.js";
import { PROGRESS, STAGE_LABEL } from "./strings.js";

const USAGE_LIMIT = "LLM_USAGE_LIMIT";

function renderJob(container, job) {
  const bar = el("progress", "bar");
  bar.max = job.total || 1;
  if (job.total > 0) bar.value = job.done;
  const label = STAGE_LABEL[job.stage] ?? PROGRESS.running;
  const counter = job.total > 0 ? PROGRESS.counter.replace("{done}", job.done).replace("{total}", job.total) : "";
  container.replaceChildren(el("p", "progress-stage", label), bar, el("p", "progress-count", counter));
}

export function showError(container, issues) {
  container.hidden = false;
  container.replaceChildren(el("h3", "progress-error-title", "Не получилось"));
  for (const issue of issues) {
    const known = issue.code === USAGE_LIMIT ? `${PROGRESS.usageLimit} ${issue.message}` : issue.message || issueText(issue);
    container.append(el("p", "progress-error", known));
  }
}

// Показывает ход задачи и возвращает итоговый снимок; панель скрывается при успехе.
export async function watchJob(container) {
  container.hidden = false;
  const job = await pollJob((tick) => renderJob(container, tick));
  if (job.status === "error") {
    showError(container, job.issues ?? []);
  } else {
    container.hidden = true;
    container.replaceChildren();
  }
  return job;
}
