"""Переголосования и подъём из текста: без вызовов модели, на готовых ответах."""
import unittest

from spotgen import formspec
from spotgen.dialog import fill_ballots
from spotgen.normalizer import drop_unsupported, to_strict

TIE = [
    {"target": 7, "voters": [1, 2, 3]}, {"target": 8, "voters": [5, 6, 7]}, {"target": 2, "voters": [8, 9, 10]},
]
TEXT = "Голосуют: 7 — 1 2 3, 8 — 5 6 7, 2 — 8 9 10. За подъём 1 2 3 5 6. Никто не голосовал за подъём."
QUOTE = "7 — 1 2 3, 8 — 5 6 7, 2 — 8 9 10"


def vote(day=2, ballots=TIE, **extra) -> dict:
    return {"type": "vote", "day": day, "ballots": ballots, "quote": QUOTE, **extra}


def nomination(target: int, by: int) -> dict:
    return {"type": "nomination", "day": 2, "by": by, "target": target, "quote": "x"}


def answer(*events, phase=None, question=None) -> dict:
    log = [
        {"type": "split", "day": 1, "seats": [1, 2], "decidedBy": 10, "quote": "x"},
        {"type": "killed", "night": 1, "seat": 4, "quote": "x"},
        nomination(7, 1), nomination(8, 3), nomination(2, 6), *events,
    ]
    return {
        "topic": None, "heroSeat": 5, "criticalRound": None, "phase": phase, "question": question,
        "events": log, "speechTags": [], "trueRoles": [], "sheriffChecks": [], "donChecks": [],
        "agreement": [], "tableFacts": [],
    }


def votes_of(strict: dict) -> list[dict]:
    return [e for e in strict["situation"]["publicLog"] if e["type"] == "vote"]


def lift_after_checking(**extra):
    data = answer(vote(), vote(**extra))
    cleaned, dropped = drop_unsupported(data, TEXT)
    events = [e for e in cleaned["events"] if e["type"] == "vote"]
    return events[-1].get("liftVoters"), dropped


class LiftQuotes(unittest.TestCase):
    def test_quoted_voters_survive(self):
        voters, _ = lift_after_checking(liftVoters=[1, 2, 3, 5, 6], liftQuote="За подъём 1 2 3 5 6")
        self.assertEqual(voters, [1, 2, 3, 5, 6])

    def test_wrong_quote_drops_them_with_a_note(self):
        voters, dropped = lift_after_checking(liftVoters=[1, 9], liftQuote="За подъём 1 2")
        self.assertIsNone(voters)
        self.assertIn("голоса за подъём: [1, 9]", dropped)

    def test_nobody_needs_a_quote_about_the_lift(self):
        self.assertEqual(lift_after_checking(liftVoters=[], liftQuote="Никто не голосовал за подъём")[0], [])
        self.assertIsNone(lift_after_checking(liftVoters=[], liftQuote=None)[0])
        self.assertIsNone(lift_after_checking(liftVoters=[], liftQuote=QUOTE)[0])


class Rounds(unittest.TestCase):
    def test_rounds_keep_order_and_lift_lands_on_the_last(self):
        revote = [TIE[1], TIE[0], TIE[2]]
        rounds = votes_of(to_strict(answer(vote(liftVoters=[3, 1]), vote(ballots=revote)), "peaceful"))
        self.assertEqual([r["ballots"] for r in rounds], [TIE, revote])
        self.assertEqual([r.get("liftVoters") for r in rounds], [None, [1, 3]])

    def test_each_everyone_except_round_uses_its_own_source(self):
        first = vote(ballots=None, allTarget=7, allExcept=[8])
        second = vote(ballots=None, allTarget=8, allExcept=[7])
        rounds = votes_of(to_strict(answer(first, second), "peaceful"))
        self.assertEqual([r["_partial"]["target"] for r in rounds], [7, 8])

    def test_unknown_second_round_is_a_gap_in_the_form(self):
        night = {"period": "night", "number": 2, "stage": "night"}
        strict = to_strict(answer(vote(), vote(ballots=None, liftVoters=[1]), phase=night), "peaceful")
        form, _ = formspec.strict_to_form(strict, "peaceful")
        check = formspec.check_form(form)
        self.assertIn("days.2.votes", {m.field for m in check.missing})
        self.assertNotIn("LIFT_UNEXPECTED", {e.code for e in check.errors})

    def test_lift_moment_turns_vote_into_free(self):
        phase = {"period": "day", "number": 2, "stage": "vote"}
        question = {"type": "vote", "text": "В кого голосуете?"}
        notes: list[str] = []
        strict = to_strict(answer(vote(), vote(), phase=phase, question=question), "peaceful", notes)
        self.assertEqual(strict["situation"]["question"]["type"], "free")
        self.assertTrue(any("подъём" in n for n in notes))

    def test_named_leavers_without_lift_voters_stay_in_the_form(self):
        gone = [{"type": "eliminated", "day": 2, "seat": s, "how": "voted", "quote": "x"} for s in (7, 8, 2)]
        form, _ = formspec.strict_to_form(to_strict(answer(vote(), vote(), *gone), "peaceful"))
        self.assertEqual([e["seat"] for e in form["days"][0]["eliminated"]], [7, 8, 2])


class Dialog(unittest.TestCase):
    def raw(self):
        phase = {"period": "day", "number": 2, "stage": "vote"}
        question = {"type": "vote", "text": "В кого голосуете?"}
        return to_strict(answer(vote(ballots=None), vote(ballots=None), phase=phase, question=question), "peaceful")

    def test_rounds_of_one_day_are_asked_differently(self):
        asked: list[str] = []

        def ask(prompt: str) -> str:
            asked.append(prompt)
            return "7: 1 2 3; 8: 5 6 7; 2: 8 9 10"

        filled = fill_ballots(self.raw(), ask)
        self.assertEqual(len(set(asked)), 2)
        self.assertIn("круг 1", asked[0])
        self.assertIn("переголосование между 2, 7 и 8", asked[1])
        self.assertEqual(filled["situation"]["question"]["type"], "free")


if __name__ == "__main__":
    unittest.main()
