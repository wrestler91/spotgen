import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

from spotgen import config, formspec
from spotgen.errors import SpotgenError
from spotgen.server import routes, security
from spotgen.server.app import Server
from spotgen.server.security import RequestError
from spotgen.server.static import build_routes


class Headers(dict):
    def get(self, key, default=None):
        return super().get(key, default)


def post_headers(length, content_type="application/json"):
    return Headers({"Content-Type": content_type, "Content-Length": str(length)})


class Guards(unittest.TestCase):
    def assert_status(self, status, fn, *args):
        with self.assertRaises(RequestError) as ctx:
            fn(*args)
        self.assertEqual(ctx.exception.status, status)

    def test_host(self):
        security.check_host("127.0.0.1:8765", 8765)
        security.check_host("localhost:8765", 8765)
        for bad in ("evil.com", "127.0.0.1:9999", None):
            self.assert_status(403, security.check_host, bad, 8765)

    def test_origin(self):
        security.check_origin("http://127.0.0.1:8765", 8765)
        for bad in (None, "http://evil.com", "http://127.0.0.1:1"):
            self.assert_status(403, security.check_origin, bad, 8765)

    def test_token(self):
        security.check_token("abc", "abc")
        for bad in (None, "", "abd"):
            self.assert_status(403, security.check_token, bad, "abc")

    def test_read_json_rules(self):
        body = b'{"a": 1}'
        self.assertEqual(security.read_json(post_headers(len(body)), io.BytesIO(body)), {"a": 1})
        self.assert_status(415, security.read_json, post_headers(2, "text/plain"), io.BytesIO(b"{}"))
        self.assert_status(413, security.read_json, post_headers(config.MAX_BODY_BYTES + 1), io.BytesIO(b""))
        self.assert_status(400, security.read_json, post_headers(3), io.BytesIO(b"{a}"))
        self.assert_status(400, security.read_json, post_headers(2), io.BytesIO(b"[]"))
        self.assert_status(411, security.read_json, Headers({"Content-Type": "application/json"}), io.BytesIO(b"{}"))


class StaticRoutes(unittest.TestCase):
    def test_whitelist(self):
        routes = build_routes()
        for path in ("/../config.py", "/ui/tests/model.test.js", "/site/js/strings.js", "/tests/model.test.js"):
            self.assertNotIn(path, routes)
        for path in ("/", "/js/main.js", "/site/css/tokens.css"):
            self.assertIn(path, routes)


class KeepRun(unittest.TestCase):
    def hint(self, code: str) -> str:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "world.json").write_text("{}", encoding="utf-8")
            err = routes._keep_run(SpotgenError.of(code, "x"), SimpleNamespace(path=Path(folder)), resume=True)
        return err.issues[-1].message

    def test_from_player_only_for_equal_or_weak_grades(self):
        for code in ("FLAT_GRADES", "NO_BEST_OPTION"):
            self.assertTrue(self.hint(code).endswith("--from player"), code)
        self.assertNotIn("--from", self.hint("LLM_USAGE_LIMIT"))


class LiveServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Server(0)
        cls.port = cls.server.port
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def call(self, path, body=None, token=None, origin=True, host=None):
        headers = {}
        if host:
            headers["Host"] = host
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
            if origin:
                headers["Origin"] = self.base
            if token:
                headers[config.TOKEN_HEADER] = token
        request = urllib.request.Request(self.base + path, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as err:
            return err.code, dict(err.headers), err.read()

    def test_index_has_csp(self):
        status, headers, _ = self.call("/")
        self.assertEqual(status, 200)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_foreign_host_is_rejected(self):
        self.assertEqual(self.call("/api/session", host="evil.com")[0], 403)

    def test_post_without_token_is_forbidden(self):
        self.assertEqual(self.call("/api/form/check", {"form": {}})[0], 403)

    def test_post_without_origin_is_forbidden(self):
        self.assertEqual(self.call("/api/form/check", {"form": {}}, token=self.server.state.token, origin=False)[0], 403)

    def test_form_check_with_token(self):
        example = json.loads((Path(config.TOOL_DIR) / "examples" / "sheriff.json").read_text(encoding="utf-8"))
        form, _ = formspec.strict_to_form(example)
        status, _, raw = self.call("/api/form/check", {"form": form}, token=self.server.state.token)
        self.assertEqual(status, 200)
        reply = json.loads(raw)
        self.assertTrue(reply["ok"] and reply["data"]["ok"])

    def post(self, path, body):
        status, _, raw = self.call(path, body, token=self.server.state.token)
        return status, json.loads(raw)

    def test_analyze_incomplete_form_is_422_without_job(self):
        form, _ = formspec.strict_to_form(json.loads(
            (Path(config.TOOL_DIR) / "examples" / "sheriff.json").read_text(encoding="utf-8")))
        form["sheriffChecks"] = []
        status, reply = self.post("/api/analyze", {"form": form})
        self.assertEqual(status, 422)
        self.assertIn("sheriffChecks", {i["field"] for i in reply["issues"]})
        self.assertIsNone(self.server.state.jobs.current())

    def test_feedback_answer_without_session_is_409(self):
        status, reply = self.post("/api/feedback/answer", {"value": "5"})
        self.assertEqual(status, 409)
        self.assertEqual(reply["issues"][0]["code"], "NO_FEEDBACK")

    def test_feedback_start_without_run_is_409(self):
        status, reply = self.post("/api/feedback/start", {})
        self.assertEqual((status, reply["issues"][0]["code"]), (409, "NO_RUN"))

    def test_normalize_rejects_unknown_role_and_empty_text(self):
        self.assertEqual(self.post("/api/normalize", {"text": "x", "role": "king"})[0], 400)
        self.assertEqual(self.post("/api/normalize", {"text": "  ", "role": "mafia"})[0], 400)
        self.assertIsNone(self.server.state.jobs.current())

    def test_unknown_path_is_404(self):
        self.assertEqual(self.call("/api/nothing")[0], 404)

    def test_state_and_session(self):
        status, _, raw = self.call("/api/session")
        self.assertEqual(json.loads(raw)["data"]["token"], self.server.state.token)
        self.assertEqual(self.call("/api/state")[0], 200)


if __name__ == "__main__":
    unittest.main()
