// Клиент локального API. Всегда возвращает конверт {ok, data | issues}.
import { UI } from "./strings.js";

const TOKEN_HEADER = "X-Spotgen-Token";
let tokenPromise = null;

function networkFailure() {
  return { ok: false, issues: [{ code: "NETWORK", message: UI.serverErrors.NETWORK }] };
}

async function request(path, options) {
  try {
    const response = await fetch(path, options);
    return await response.json();
  } catch {
    return networkFailure();
  }
}

export function getToken() {
  if (tokenPromise === null) {
    tokenPromise = request("/api/session").then((reply) => {
      if (!reply.ok) {
        tokenPromise = null;
        return null;
      }
      return reply.data.token;
    });
  }
  return tokenPromise;
}

export function apiGet(path) {
  return request(path);
}

export async function apiPost(path, body) {
  const token = await getToken();
  if (token === null) {
    return networkFailure();
  }
  return request(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", [TOKEN_HEADER]: token },
    body: JSON.stringify(body),
  });
}

export function issueText(issue) {
  return UI.serverErrors[issue.code] ?? issue.message ?? UI.unknownError;
}
