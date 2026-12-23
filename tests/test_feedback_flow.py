import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from spotgen import config, feedback_flow
from spotgen.errors import SpotgenError
from spotgen.feedback_flow import AnswerError, Ask, FeedbackSession, Finished
from spotgen.runlog import RunLog

EXAMPLE = Path(config.TOOL_DIR) / "examples" / "sheriff.json"

OK_DATA = {
    "status": "ok", "title": "Заголовок", "situation": "Ситуация", "signs": ["признак"],
    "principle": "Принцип", "reasoning": "Принцип\n\nДоводы",
    "options": [{"action": "Проверить 2", "target": 2, "grade": "лучший", "comment": "верно"}],
}


def make_run(root: Path) -> RunLog:
    run = RunLog(root / "run")
    run.write("world.json", json.loads(EXAMPLE.read_text(encoding="utf-8")))
    run.write("player.json", {
        "analysis": "", "winPlan": "", "chosen": "a",
        "options": [
            {"id": "a", "action": {"type": "check", "target": 2}, "text": "речь"},
            {"id": "b", "action": {"type": "check", "target": 3}, "text": "речь 2"},
        ],
    })
    run.write("verdict.json", {
        "grades": [["a", "best", "лучше"], ["b", "err", "хуже"]],
        "explanation": {"principle": "Принцип"}, "difficulty": "easy",
        "promoted": False, "disagreement": False, "reasons": [],
    })
    return run


class Agent:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = 0

    def __call__(self, *args):
        self.calls += 1
        return self.answers.pop(0) if self.answers else OK_DATA


class FlowCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_log = make_run(Path(tmp.name))
        patches = [
            mock.patch.object(feedback_flow.references, "find_same", return_value=None),
            mock.patch.object(feedback_flow.references, "planned_path", return_value=Path("ref/001.md")),
            mock.patch.object(feedback_flow.references, "save_reference", return_value=Path("ref/001.md")),
            mock.patch.object(feedback_flow, "load_knowledge", return_value=object()),
        ]
        self.mocks = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)
        self.find_same, _, self.save, _ = self.mocks

    def session(self, *answers):
        return FeedbackSession(self.run_log, agent=Agent(*answers))


class ScoreFlow(FlowCase):
    def test_top_score_goes_straight_to_save_and_saves(self):
        session = self.session()
        self.assertEqual(session.begin().key, "score")
        step = session.reply("5")
        self.assertEqual(step.key, "save")
        self.assertIn("## Ситуация", step.preview)
        done = session.reply("да")
        self.assertEqual(done, Finished("saved", Path("ref/001.md")))
        self.save.assert_called_once()

    def test_correction_path_with_clarify_and_fix_then_decline_save(self):
        clarify = {"status": "clarify", "questions": ["Почему?", "Кто?"]}
        session = self.session(clarify)
        session.begin()
        self.assertEqual(session.reply("3").key, "rationale_ok")
        self.assertEqual(session.reply("нет").key, "rationale")
        self.assertEqual(session.reply("Мой довод").key, "options")
        first = session.reply("")
        self.assertEqual((first.key, first.detail), ("clarify", "Почему?"))
        second = session.reply("потому")
        self.assertEqual((second.key, second.detail), ("clarify", "Кто?"))
        fix = session.reply("он")
        self.assertEqual(fix.key, "fix")
        self.assertIn("## Ситуация", fix.preview)
        self.assertEqual(session.reply("").key, "save")
        self.assertEqual(session.reply("нет"), Finished("cancelled", None))
        self.save.assert_not_called()
        draft = self.run_log.read("feedback.json")["feedback"]
        self.assertEqual(len(draft["clarifications"]), 2)

    def test_fix_text_runs_another_agent_round(self):
        agent = Agent(OK_DATA, OK_DATA)
        session = FeedbackSession(self.run_log, agent=agent)
        session.begin()
        session.reply("2")
        session.reply("да")
        self.assertEqual(session.reply("").key, "fix")
        self.assertEqual(session.reply("поправь").key, "fix")
        self.assertEqual(agent.calls, 2)


class Validation(FlowCase):
    def test_invalid_answers_keep_same_ask(self):
        session = self.session()
        first = session.begin()
        with self.assertRaises(AnswerError):
            session.reply("7")
        self.assertEqual(session.reply("3").key, "rationale_ok")
        with self.assertRaises(AnswerError):
            session.reply("может")
        self.assertEqual(session._state.pending.key, "rationale_ok")
        self.assertEqual(first.key, "score")

    def test_required_text_rejects_empty(self):
        session = self.session()
        session.begin()
        session.reply("3")
        session.reply("нет")
        with self.assertRaises(AnswerError):
            session.reply("  \n ")

    def test_cancel_word_on_text_ask(self):
        session = self.session()
        session.begin()
        session.reply("3")
        session.reply("нет")
        self.assertEqual(session.reply("Отмена."), Finished("cancelled", None))

    def test_cancel_method_writes_nothing(self):
        session = self.session()
        session.begin()
        self.assertEqual(session.cancel(), Finished("cancelled", None))
        self.save.assert_not_called()


class ReplaceAndDraft(FlowCase):
    def test_existing_reference_asks_replace_before_agent(self):
        self.find_same.return_value = mock.Mock(path="peaceful/x/001.md")
        agent = Agent()
        session = FeedbackSession(self.run_log, agent=agent)
        session.begin()
        step = session.reply("5")
        self.assertEqual((step.key, step.detail), ("replace", "peaceful/x/001.md"))
        self.assertEqual(session.reply("нет"), Finished("cancelled", None))
        self.assertEqual(agent.calls, 0)

    def test_saved_draft_with_same_result_is_offered(self):
        first = self.session()
        first.begin()
        first.reply("5")
        again = self.session()
        step = again.begin()
        self.assertEqual((step.key, step.detail), ("resume_draft", "5"))
        self.assertEqual(again.reply("да").key, "save")

    def test_declined_draft_asks_score(self):
        first = self.session()
        first.begin()
        first.reply("5")
        again = self.session()
        again.begin()
        self.assertEqual(again.reply("нет").key, "score")


class Rounds(FlowCase):
    def test_round_limit_raises(self):
        clarify = {"status": "clarify", "questions": ["Вопрос?"]}
        session = FeedbackSession(self.run_log, agent=Agent(*[clarify] * 9))
        session.begin()
        session.reply("2")
        session.reply("да")
        step = session.reply("")
        with self.assertRaises(SpotgenError) as ctx:
            for _ in range(10):
                step = session.reply("ответ")
        self.assertEqual(ctx.exception.issues[0].code, "FEEDBACK_ROUNDS")
        self.assertIsInstance(step, Ask)


if __name__ == "__main__":
    unittest.main()
