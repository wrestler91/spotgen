// Опрос состояния фоновой задачи. Промис завершается, когда задача перестала выполняться.
import { apiGet } from "./api.js";

export const POLL_MS = 1500;

export function pollJob(onTick) {
  return new Promise((resolve) => {
    const tick = async () => {
      const reply = await apiGet("/api/state");
      if (!reply.ok) {
        resolve({ status: "error", issues: reply.issues });
        return;
      }
      const job = reply.data.job;
      if (job) onTick(job);
      if (!job || job.status !== "running") {
        resolve(job ?? { status: "error", issues: [] });
        return;
      }
      setTimeout(tick, POLL_MS);
    };
    tick();
  });
}
