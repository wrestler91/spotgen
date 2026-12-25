import copy
import json
import os
import unittest
from pathlib import Path

from spotgen import config, formspec

EXAMPLES = Path(config.TOOL_DIR) / "examples"
NAMES = ("peaceful", "sheriff", "mafia", "don")
FIXTURE = Path(config.TOOL_DIR) / "tests" / "fixtures" / "example_forms.json"
NINE = [1, 2, 3, 5, 6, 7, 8, 9, 10]  # день 2 примера шерифа: убит 4-й


def load(name: str) -> dict:
    return json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))


def canonical(strict: dict) -> dict:
    out = copy.deepcopy(strict)
    if "world" in out and "trueRoles" in out["world"]:
        out["world"]["trueRoles"].sort(key=lambda r: r["seat"])
    return out


def form_of(name: str) -> dict:
    return formspec.strict_to_form(load(name))[0]


def fields(issues) -> set:
    return {i.field for i in issues}


class RoundTrip(unittest.TestCase):
    def test_examples_survive_strict_form_strict(self):
        for name in NAMES:
            with self.subTest(name):
                example = load(name)
                form, _ = formspec.strict_to_form(example)
                self.assertEqual(canonical(formspec.form_to_strict(form)), canonical(example))

    def test_example_forms_are_complete(self):
        for name in NAMES:
            with self.subTest(name):
                check = formspec.check_form(form_of(name))
                self.assertEqual((check.missing, check.errors), ((), ()))
                self.assertTrue(check.ok)
                self.assertIsNotNone(check.strict)


class LiftedSplit(unittest.TestCase):
    """День 1: стол поднял обоих попиленных — оба уходят."""

    def lifted_form(self):
        form = {
            **form_of("sheriff"), "nights": [], "days": [],
            "split": {"partner": 2, "decidedBy": 10, "lifted": True, "voters": [3, 4, 5, 6, 7, 8]},
        }
        return form, [1, 2]

    def test_both_leave_on_day_one(self):
        form, pair = self.lifted_form()
        strict = formspec.form_to_strict(form)
        day_one = [e for e in strict["situation"]["publicLog"] if e.get("day") == 1]
        self.assertEqual([e["type"] for e in day_one], ["split", "eliminated", "eliminated"])
        self.assertEqual([e["seat"] for e in day_one[1:]], pair)
        gone = [s["n"] for s in strict["situation"]["seats"] if s["status"] == "voted"]
        self.assertTrue(set(pair) <= set(gone))

    def test_round_trip_keeps_flag(self):
        form, _ = self.lifted_form()
        back, _ = formspec.strict_to_form(formspec.form_to_strict(form))
        self.assertTrue(back["split"]["lifted"])
        self.assertNotIn(1, [d["day"] for d in back["days"]])


class LiftVotes(unittest.TestCase):
    def form(self, **split):
        return {**form_of("sheriff"), "split": {"partner": 2, "decidedBy": 10, **split}}

    def test_votes_are_kept_when_pair_stays(self):
        strict = formspec.form_to_strict(self.form(voters=[7, 4, 5]))
        self.assertEqual(strict["situation"]["publicLog"][0]["liftVoters"], [4, 5, 7])
        back, _ = formspec.strict_to_form(strict)
        self.assertEqual(back["split"]["voters"], [4, 5, 7])
        self.assertFalse(back["split"].get("lifted"))
        self.assertEqual(formspec.check_form(self.form(voters=[4, 5, 7])).errors, ())

    def test_votes_must_agree_with_outcome(self):
        for split in ({"lifted": True}, {"lifted": True, "voters": [4, 5, 7]}, {"voters": [2, 3, 4, 5, 6, 7]}):
            with self.subTest(split):
                self.assertIn("split", fields(formspec.check_form(self.form(**split)).errors))


class VoteBeforeVoting(unittest.TestCase):
    def form(self, stage, nominations):
        return {
            **form_of("sheriff"),
            "decision": {"period": "day", "number": 2, "stage": stage},
            "question": {"type": "vote", "text": "В кого голосуете?"},
            "nights": [{"night": 1, "outcome": "killed", "seat": 4}],
            "days": [{"day": 2, "nominations": nominations, "votes": [], "eliminated": []}],
            "sheriffChecks": [{"night": 1, "seat": 2, "result": "red"}],
            "donChecks": [{"night": 1, "seat": 3, "result": "notSheriff"}],
            "speechTags": [],
        }

    def test_vote_question_works_on_every_day_stage(self):
        noms = [{"by": 3, "target": 10}, {"by": 5, "target": 8}, {"by": 10, "target": 7}]
        for stage in ("speeches", "nomination", "vote"):
            with self.subTest(stage):
                check = formspec.check_form(self.form(stage, noms))
                self.assertEqual((check.missing, check.errors), ((), ()))

    def test_vote_question_needs_nominations(self):
        for stage in ("speeches", "nomination", "vote"):
            with self.subTest(stage):
                self.assertIn("days.2.nominations", fields(formspec.check_form(self.form(stage, [])).missing))


class DonFoundSheriff(unittest.TestCase):
    def missing(self, don_seat):
        base = form_of("sheriff")
        sheriff = base["trueRoles"]["sheriff"]
        form = {
            **base, "decision": {"period": "night", "number": 3, "stage": "night"},
            "donChecks": [{"night": 1, "seat": sheriff if don_seat == "sheriff" else don_seat, "result": "notSheriff" if don_seat != "sheriff" else "sheriff"}],
        }
        return [i.message for i in formspec.check_form(form).missing if i.field == "donChecks"]

    def test_later_checks_are_optional_once_found(self):
        self.assertEqual(self.missing("sheriff"), [])

    def test_later_checks_stay_required_until_found(self):
        self.assertEqual(len(self.missing(3)), 1)


class FarewellSpeech(unittest.TestCase):
    """Убитый ночью говорит на следующий день; позже — уже нет."""

    def codes(self, day):
        form = day_form([LEADER], out=(2,), speechTags=[{"day": day, "speaker": 4, "tag": "vague"}])
        return [e.code for e in formspec.check_form(form).errors]

    def test_night_victim_speaks_next_day(self):
        self.assertNotIn("SPEAKER_OUT", self.codes(2))

    def test_no_speech_after_that(self):
        self.assertIn("SPEAKER_OUT", self.codes(3))


class HeroRole(unittest.TestCase):
    def test_roles_by_seat(self):
        form = form_of("sheriff")
        self.assertEqual(formspec.hero_role(form), "sheriff")
        self.assertEqual(formspec.hero_role({**form, "heroSeat": 6}), "mafia")
        self.assertEqual(formspec.hero_role({**form, "heroSeat": 10}), "don")
        self.assertEqual(formspec.hero_role({**form, "heroSeat": 3}), "peaceful")
        self.assertIsNone(formspec.hero_role({**form, "heroSeat": None}))


class Requirements(unittest.TestCase):
    def test_sheriff_checks_are_required(self):
        check = formspec.check_form({**form_of("sheriff"), "sheriffChecks": []})
        self.assertIn("sheriffChecks", fields(check.missing))
        self.assertFalse(check.ok)

    def test_nominations_of_finished_day_are_required(self):
        form = form_of("sheriff")
        form["days"] = [{**d, "nominations": []} if d["day"] == 2 else d for d in form["days"]]
        self.assertIn("days.2.nominations", fields(formspec.check_form(form).missing))

    def test_night_one_decision_needs_no_days(self):
        form = {**form_of("sheriff"), "decision": {"period": "night", "number": 1, "stage": "night"},
                "days": [], "nights": [], "sheriffChecks": [], "donChecks": [], "agreement": [],
                "question": {"type": "check", "text": "Кого?"}}
        missing = formspec.check_form(form).missing
        self.assertFalse([m for m in missing if m.field.startswith(("days.", "nights."))])

    def test_day_two_speeches_needs_no_day_blocks(self):
        form = {**form_of("sheriff"), "decision": {"period": "day", "number": 2, "stage": "speeches"},
                "days": [], "sheriffChecks": [], "donChecks": [], "question": {"type": "free", "text": "Как?"},
                "nights": [n for n in form_of("sheriff")["nights"] if n["night"] == 1]}
        missing = formspec.check_form(form).missing
        self.assertFalse([m for m in missing if m.field.startswith("days.")])

    def test_day_two_vote_needs_nominations(self):
        form = {**form_of("sheriff"), "decision": {"period": "day", "number": 2, "stage": "vote"},
                "days": [], "sheriffChecks": [], "donChecks": [],
                "nights": [n for n in form_of("sheriff")["nights"] if n["night"] == 1],
                "question": {"type": "vote", "text": "В кого?"}}
        self.assertIn("days.2.nominations", fields(formspec.check_form(form).missing))

    def test_first_night_miss_is_error(self):
        form = form_of("sheriff")
        form["nights"] = [{"night": 1, "outcome": "miss", "seat": None}, *form["nights"][1:]]
        self.assertIn("nights.1", fields(formspec.check_form(form).errors))

    def test_role_mismatch(self):
        check = formspec.check_form({**form_of("sheriff"), "expectedRole": "don"})
        self.assertEqual([e.code for e in check.errors], ["ROLE_MISMATCH"])
        self.assertEqual(check.errors[0].field, "trueRoles")

    def test_schema_violation_reports_field(self):
        check = formspec.check_form({**form_of("sheriff"), "heroSeat": 11})
        self.assertEqual(check.errors[0].code, "FORM_SCHEMA")
        self.assertEqual(check.errors[0].field, "heroSeat")

    def test_content_after_decision_is_error(self):
        form = form_of("sheriff")
        form["nights"] = [*form["nights"], {"night": 3, "outcome": "killed", "seat": 3}]
        self.assertIn("nights.3", fields(formspec.check_form(form).errors))


class PartialInput(unittest.TestCase):
    def test_partial_normalizer_output_converts(self):
        strict = load("sheriff")
        strict["situation"]["phase"] = None
        strict["situation"]["hero"]["seat"] = None
        strict["situation"].pop("question")
        vote = next(e for e in strict["situation"]["publicLog"] if e["type"] == "vote" and e["day"] == 3)
        vote["ballots"] = None
        vote["_partial"] = {"target": 9, "voters": [1, 3], "missing": [5]}
        form, notes = formspec.strict_to_form(strict, "sheriff")
        self.assertIsNone(form["decision"])
        self.assertIsNone(form["heroSeat"])
        self.assertIsNone(form["question"])
        self.assertEqual(form["expectedRole"], "sheriff")
        self.assertTrue(any("День 3" in n for n in notes))
        self.assertEqual(form["days"][1]["votes"], [[]])
        self.assertIn("decision", fields(formspec.check_form(form).missing))


class Meta(unittest.TestCase):
    def test_question_types(self):
        self.assertEqual(formspec.question_types("peaceful", "night", "night"), ())
        self.assertEqual(formspec.question_types("sheriff", "night", "night"), ("check", "free"))
        self.assertEqual(formspec.question_types("mafia", "day", "vote"), ("vote", "free"))

    def test_meta_has_topics_and_defaults(self):
        data = formspec.meta()
        self.assertTrue(data["topics"])
        self.assertEqual(data["questionTypes"]["sheriff/night/night"], ["check", "free"])
        self.assertIn("check", data["questionDefaults"])


def ballots(**votes) -> list:
    return [{"target": int(k[1:]), "voters": v} for k, v in votes.items()]


THREE = ballots(s2=[1, 2, 3], s7=[5, 6, 7], s8=[8, 9, 10])
LEADER = ballots(s2=[1, 2, 3, 5, 6], s7=[7, 8, 9], s8=[10])


def day_form(votes, stage=None, lift=None, out=(), nominees=(2, 7, 8), **extra) -> dict:
    """День 2 на девятерых; `stage` — день решения, иначе решение в ночь 2."""
    base = form_of("sheriff")
    day = {
        "day": 2, "nominations": [{"by": by, "target": t} for by, t in zip((1, 3, 6, 9), nominees)],
        "votes": votes, "eliminated": [{"seat": s, "how": "voted"} for s in out],
    }
    if lift is not None:
        day["liftVoters"] = lift
    decision = {"period": "day", "number": 2, "stage": stage} if stage else {"period": "night", "number": 2, "stage": "night"}
    kind = "free" if stage else "check"
    return {
        **base, "topic": "raise-all", "decision": decision, "question": {"type": kind, "text": "Как?"},
        "days": [day], "nights": [{"night": 1, "outcome": "killed", "seat": 4}], "speechTags": [], "tableFacts": [],
        "sheriffChecks": base["sheriffChecks"][:1], "donChecks": base["donChecks"][:1], "agreement": [],
        **extra,
    }


def found(form) -> set:
    check = formspec.check_form(form)
    return {(i.field, i.code) for i in (*check.missing, *check.errors)}


class ExampleForms(unittest.TestCase):
    """Формы примеров, которые читают тесты страницы."""

    def test_fixture_matches_the_converter(self):
        fresh = {name: form_of(name) for name in NAMES}
        if os.environ.get("UPDATE_FIXTURES") == "1":
            FIXTURE.write_text(json.dumps(fresh, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.assertEqual(
            json.loads(FIXTURE.read_text(encoding="utf-8")), fresh,
            "обнови: UPDATE_FIXTURES=1 python3 -m unittest tests.test_formspec",
        )


class VoteDays(unittest.TestCase):
    def test_rounds_and_lift_survive_the_round_trip(self):
        for lift, out in (([], ()), (NINE[:5], (2, 7, 8))):
            with self.subTest(lift):
                form = day_form([THREE, THREE], lift=lift, out=out)
                back, _ = formspec.strict_to_form(formspec.form_to_strict(form))
                self.assertEqual(back["days"][0]["votes"], [THREE, THREE])
                self.assertEqual(back["days"][0]["liftVoters"], lift)
                self.assertEqual(found(form), set())

    def test_gaps_name_their_field(self):
        for name, form, field in (
            ("no rounds", day_form([]), "days.2.votes"),
            ("empty round in the middle", day_form([[], THREE]), "days.2.votes"),
            ("incomplete", day_form([THREE[:1]]), "days.2.votes"),
            ("revote needed", day_form([THREE]), "days.2.votes"),
            ("lift unknown", day_form([THREE, THREE]), "days.2.lift"),
        ):
            with self.subTest(name):
                self.assertEqual(found(form), {(field, "FORM_MISSING")})

    def test_errors_name_their_field(self):
        for name, form, expected in (
            ("wrong out", day_form([LEADER], out=(7,)), ("days.2.eliminated", "VOTED_MISMATCH")),
            ("extra lift", day_form([LEADER], lift=[], out=(2,)), ("days.2.lift", "LIFT_UNEXPECTED")),
            ("not nominated", day_form([LEADER], nominees=(2, 7), out=(2,)), ("days.2.votes", "VOTE_CANDIDATES")),
            ("closed", day_form([LEADER], stage="vote"), ("days.2.votes", "DAY_CLOSED")),
            ("lift already voted", day_form([THREE, THREE], stage="vote", lift=[]), ("days.2", "FORM_AFTER_DECISION")),
        ):
            with self.subTest(name):
                self.assertIn(expected, found(form))

    def test_lift_passes_the_full_check(self):
        """Полная проверка запускает check.mjs: порог `checkLifts` совпадает с нашим."""
        for voters, out in ((NINE[:4], ()), (NINE[:5], (2, 7, 8))):
            with self.subTest(len(voters)):
                check = formspec.check_form(day_form([THREE, THREE], lift=voters, out=out))
                self.assertEqual((check.missing, check.errors), ((), ()))

    def test_decision_day_revote_and_lift(self):
        for rounds in ([], [THREE], [THREE, THREE]):
            with self.subTest(len(rounds)):
                self.assertEqual(found(day_form(rounds, stage="vote")), set())

    def test_two_targets_and_self_target(self):
        vote = {"type": "vote", "text": "В кого?"}
        two = formspec.check_form(day_form([], stage="vote", nominees=(2, 7), question=vote))
        self.assertEqual((two.missing, two.errors, two.warnings), ((), (), ()))
        own = formspec.check_form(day_form([], stage="vote", nominees=(5, 7), question=vote))
        self.assertIn(("question", "SELF_TARGET"), {(w.field, w.code) for w in own.warnings})


class TableFacts(unittest.TestCase):
    def test_facts_have_exact_fields(self):
        night = lambda **kw: [{"night": 1, "outcome": "killed", "seat": 4, **kw}]  # noqa: E731
        base = day_form([LEADER], out=(2,))
        for name, changes, expected in (
            ("victim out", {"nights": [*night(), {"night": 2, "outcome": "killed", "seat": 4}],
                            "decision": {"period": "night", "number": 3, "stage": "night"}},
             ("nights.2", "NIGHT_VICTIM_OUT")),
            ("hero out", {"heroSeat": 4}, ("heroSeat", "HERO_OUT")),
            ("fouls", {"fouls": {"3": 4}}, ("fouls", "FOULS_NOT_REMOVED")),
            ("best move size", {"nights": night(bestMove={"seats": [1, 2]})}, ("nights.1", "BEST_MOVE_SIZE")),
            ("speaker out", {"speechTags": [{"day": 3, "speaker": 4, "tag": "vague"}]},
             ("days.3.speeches", "SPEAKER_OUT")),
            ("schema in a day", {"days": [{**base["days"][0], "nominations": [{"by": 11, "target": 2}]}]},
             ("days.2.nominations", "FORM_SCHEMA")),
        ):
            with self.subTest(name):
                self.assertIn(expected, found({**base, **changes}))

    def test_day_facts(self):
        base = day_form([LEADER], out=(2,))
        day = base["days"][0]
        for name, changes, expected in (
            ("removed and voted", {"eliminated": [*day["eliminated"], {"seat": 2, "how": "removed"}]},
             ("days.2.eliminated", "ELIMINATED_TWICE")),
            ("twice", {"nominations": [*day["nominations"], {"by": 1, "target": 3}]},
             ("days.2.nominations", "NOMINATION_TWICE")),
            ("out", {"nominations": [*day["nominations"], {"by": 4, "target": 3}]},
             ("days.2.nominations", "ACTOR_OUT")),
        ):
            with self.subTest(name):
                self.assertIn(expected, found({**base, "days": [{**day, **changes}]}))

    def test_one_best_move_per_game(self):
        best = {"seats": [1, 2, 3]}
        form = day_form([LEADER], out=(2,), decision={"period": "night", "number": 3, "stage": "night"}, nights=[
            {"night": 1, "outcome": "killed", "seat": 4, "bestMove": best},
            {"night": 2, "outcome": "killed", "seat": 3, "bestMove": best},
        ])
        self.assertIn(("nights.2", "BEST_MOVE_TWICE"), found(form))


if __name__ == "__main__":
    unittest.main()
