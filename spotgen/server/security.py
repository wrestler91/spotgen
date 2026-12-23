"""Защита локального API: только свой хост и источник, токен сессии, JSON ограниченного размера."""
from __future__ import annotations

import hmac
import json

from .. import config
from ..errors import Issue

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
        "connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
JSON_TYPE = "application/json"


class RequestError(Exception):
    def __init__(self, status: int, issue: Issue):
        super().__init__(issue.message)
        self.status = status
        self.issue = issue


def _forbidden(message: str) -> RequestError:
    return RequestError(403, Issue("FORBIDDEN", message))


def allowed_hosts(port: int) -> frozenset[str]:
    return frozenset({f"127.0.0.1:{port}", f"localhost:{port}"})


def allowed_origins(port: int) -> frozenset[str]:
    return frozenset(f"http://{host}" for host in allowed_hosts(port))


def check_host(host: str | None, port: int) -> None:
    if host not in allowed_hosts(port):
        raise _forbidden("Недопустимый Host")


def check_origin(origin: str | None, port: int) -> None:
    if origin not in allowed_origins(port):
        raise _forbidden("Недопустимый Origin")


def check_token(value: str | None, token: str) -> None:
    if not value or not hmac.compare_digest(value.encode("utf-8"), token.encode("utf-8")):
        raise _forbidden("Нет токена сессии")


def read_json(headers, rfile) -> dict:
    """Тело POST: JSON-объект не больше MAX_INPUT_BYTES (+ запас на разметку)."""
    if (headers.get("Content-Type") or "").split(";")[0].strip().lower() != JSON_TYPE:
        raise RequestError(415, Issue("BAD_CONTENT_TYPE", "Нужен Content-Type: application/json"))
    length = headers.get("Content-Length")
    if length is None or not length.isdigit():
        raise RequestError(411, Issue("LENGTH_REQUIRED", "Нужен Content-Length"))
    size = int(length)
    if size > config.MAX_BODY_BYTES:
        raise RequestError(413, Issue("BODY_TOO_LARGE", f"Тело больше {config.MAX_BODY_BYTES} байт"))
    try:
        body = json.loads(rfile.read(size).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RequestError(400, Issue("BAD_JSON", "Тело запроса — не JSON"))
    if not isinstance(body, dict):
        raise RequestError(400, Issue("BAD_JSON", "Ожидался JSON-объект"))
    return body
