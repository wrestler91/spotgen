"""Локальный HTTP-сервер: слушает только 127.0.0.1, проверяет Host/Origin/токен на каждом запросе."""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .. import config
from ..errors import Issue, SpotgenError
from . import security
from .routes import GET_ROUTES, POST_ROUTES, fail
from .security import RequestError
from .state import WebState
from .static import build_routes

CONFLICT_CODES = frozenset({"JOB_BUSY", "WARNINGS_UNCONFIRMED", "NO_RUN", "NO_FEEDBACK"})


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int):
        super().__init__((config.SERVER_HOST, port), Handler)
        self.port = self.server_address[1]
        self.state = WebState()
        self.static = build_routes()


class Handler(BaseHTTPRequestHandler):
    server_version = "spotgen"
    server: Server

    # --- ответы ---

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in security.SECURITY_HEADERS.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _send_error(self, status: int, code: str, message: str) -> None:
        self._send_json(*fail([{"code": code, "message": message}], status))

    def log_message(self, format: str, *args) -> None:  # noqa: A002 - сигнатура базового класса
        """Только метод, путь и код: тела запросов и параметры не попадают в лог."""
        method, path, status = self.command, (self.path or "").split("?")[0], args[1] if len(args) > 1 else ""
        print(f"{method} {path} {status}", file=sys.stderr)

    # --- маршрутизация ---

    def _dispatch(self, routes: dict, read_body: bool) -> None:
        path = (self.path or "").split("?")[0]
        try:
            security.check_host(self.headers.get("Host"), self.server.port)
            body: dict = {}
            if read_body:
                security.check_origin(self.headers.get("Origin"), self.server.port)
                security.check_token(self.headers.get(config.TOKEN_HEADER), self.server.state.token)
            handler = routes.get(path)
            if handler is None:
                raise RequestError(404, Issue("NOT_FOUND", "Нет такого пути"))
            if read_body:
                body = security.read_json(self.headers, self.rfile)
            self._send_json(*handler(self.server.state, body))
        except RequestError as err:
            self._send_error(err.status, err.issue.code, err.issue.message)
        except SpotgenError as err:
            status = 409 if err.issues[0].code in CONFLICT_CODES else 400
            self._send_json(*fail([{"code": i.code, "message": i.message} for i in err.issues], status))

    def do_GET(self) -> None:
        path = (self.path or "").split("?")[0]
        entry = self.server.static.get(path)
        if entry is None:
            return self._dispatch(GET_ROUTES, read_body=False)
        try:
            security.check_host(self.headers.get("Host"), self.server.port)
        except RequestError as err:
            return self._send_error(err.status, err.issue.code, err.issue.message)
        file, mime = entry
        self._send(200, file.read_bytes(), mime)

    def do_POST(self) -> None:
        self._dispatch(POST_ROUTES, read_body=True)

    def _method_not_allowed(self) -> None:
        self._send_error(405, "METHOD_NOT_ALLOWED", "Метод не поддерживается")

    do_PUT = do_DELETE = do_PATCH = _method_not_allowed


def run_server(port: int) -> None:
    server = Server(port)
    print(f"spotgen: http://{config.SERVER_HOST}:{server.port}/ (Ctrl+C — остановить)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
