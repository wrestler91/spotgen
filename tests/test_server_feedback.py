import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from spotgen import feedback_flow
from spotgen.server import routes
from spotgen.server.state import WebState
from tests.test_feedback_flow import OK_DATA, make_run


def settle(state: WebState):
    for _ in range(500):
        job = state.jobs.current()
        if job.status != "running":
            return job
        time.sleep(0.01)
    raise AssertionError("job did not finish")


class FeedbackRoutes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = WebState()
        self.state.run = make_run(Path(tmp.name))
        agent = lambda *args: OK_DATA  # noqa: E731
        original = feedback_flow.FeedbackSession.__init__
        patches = [
            mock.patch.object(routes, "ensure_selftest"),
            mock.patch.object(feedback_flow.references, "find_same", return_value=None),
            mock.patch.object(feedback_flow.references, "planned_path", return_value=Path("ref/001.md")),
            mock.patch.object(feedback_flow.references, "save_reference", return_value=Path("ref/001.md")),
            mock.patch.object(feedback_flow, "load_knowledge", return_value=object()),
            mock.patch.object(
                feedback_flow.FeedbackSession, "__init__",
                lambda self, run, **kw: original(self, run, agent=agent, **kw),
            ),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.remove = mock.patch.object(type(self.state.run), "remove").start()
        self.addCleanup(mock.patch.stopall)

    def answer(self, value):
        status, _ = routes.post_feedback_answer(self.state, {"value": value})
        self.assertEqual(status, 202)
        return settle(self.state).result

    def start(self):
        self.assertEqual(routes.post_feedback_start(self.state, {})[0], 202)
        return settle(self.state).result

    def test_save_flow_removes_run(self):
        first = self.start()
        self.assertEqual(first["ask"]["key"], "score")
        self.assertIn("Принцип", first["result"])
        self.assertEqual(self.answer("5")["ask"]["key"], "save")
        outcome = self.answer("да")["outcome"]
        self.assertEqual(outcome, {"outcome": "saved", "path": "ref/001.md"})
        self.remove.assert_called_once()
        self.assertIsNone(self.state.run)

    def test_decline_keeps_run_and_invalid_answer_is_reported(self):
        self.start()
        bad = self.answer("9")
        self.assertEqual(bad["ask"]["key"], "score")
        self.assertIn("1 до 5", bad["error"])
        self.answer("5")
        self.assertEqual(self.answer("нет")["outcome"]["outcome"], "cancelled")
        self.remove.assert_not_called()
        self.assertIsNotNone(self.state.run)
        self.assertEqual(self.state.snapshot()["feedback"]["outcome"]["outcome"], "cancelled")

    def test_skip_removes_run(self):
        routes.post_feedback_skip(self.state, {})
        self.remove.assert_called_once()
        self.assertIsNone(self.state.run)

    def test_cancel_keeps_run(self):
        self.start()
        _, reply = routes.post_feedback_cancel(self.state, {})
        self.assertEqual(reply["data"]["outcome"]["outcome"], "cancelled")
        self.remove.assert_not_called()


if __name__ == "__main__":
    unittest.main()
