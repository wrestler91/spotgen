import { el } from "./dom.js";
import { issueText } from "./api.js";
import { pollJob } from "./poll.js";
import { PROGRESS, STAGE_LABEL, format } from "./strings.js";

const USAGE_LIMIT = "LLM_USAGE_LIMIT";

function setText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

function createJobView() {
  const spinner = el("span", "spinner");
  spinner.setAttribute("aria-hidden", "true");
  const stage = el("p", "progress-stage");
  stage.setAttribute("role", "status");
  return [spinner, stage, el("progress", "bar"), el("p", "progress-count")];
}

// Повторный вызов обновляет те же узлы: анимация не перезапускается.
export function renderJob(container, job) {
  if (!container.firstChild?.classList?.contains("spinner")) container.replaceChildren(...createJobView());
  const [, stage, bar, count] = container.children;
  bar.max = job.total || 1;
  if (job.total > 0) bar.value = job.done;
  setText(stage, STAGE_LABEL[job.stage] ?? PROGRESS.running);
  setText(count, job.total > 0 ? format(PROGRESS.counter, { done: job.done, total: job.total }) : "");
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
