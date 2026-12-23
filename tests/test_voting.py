import copy
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from spotgen import config, projection, prompts, views
from spotgen.day_votes import day_findings
from spotgen.errors import SpotgenError
from spotgen.guard import seal
from spotgen.judge import JudgeAnswer, aggregate
from spotgen.llm_schemas import player_schema, role_schema
from spotgen.player import option_issues, option_range
from spotgen.preflight import preflight
from spotgen.references import situation_hash
from spotgen.roles import requested_seats, run_roles
from spotgen.timeline import day_moment, legal_targets, vote_chain, vote_facts
from spotgen.world import parse_world, read_json_object

TOOL = Path(config.TOOL_DIR)
CASES = json.loads((TOOL / "tests" / "fixtures" / "voting_cases.json").read_text(encoding="utf-8"))
NINE = [1, 2, 3, 5, 6, 7, 8, 9, 10]  # день 2 примера шерифа: убит 4-й


def example(name: str) -> dict:
    return read_json_object(str(TOOL / "examples" / f"{name}.json"))


def ballots(**votes) -> list[dict]:
    return [{"target": int(k[1:]), "voters": v} for k, v in votes.items()]


THREE = ballots(s2=[1, 2, 3], s7=[5, 6, 7], s8=[8, 9, 10])
LEADER = ballots(s2=[1, 2, 3, 5, 6], s7=[7, 8, 9], s8=[10])
PAIR = ballots(s2=[1, 6, 9, 10], s7=[2, 3, 5, 8], s8=[7])


def day_two(rounds, stage="vote", question=None, lift_voters=None, out=(), nominees=(2, 7, 8)) -> dict:
    """День 2 на девятерых: шериф на 5-м, убит 4-й."""
    raw = example("sheriff")
    sit, world = raw["situation"], raw["world"]
    log = sit["publicLog"][:3]
    log += [{"type": "nomination", "day": 2, "by": by, "target": t} for by, t in zip((1, 3, 6, 9), nominees)]
    log += [{"type": "vote", "day": 2, "ballots": r} for r in rounds]
    if lift_voters is not None:
        log[-1]["liftVoters"] = lift_voters
    log += [{"type": "eliminated", "day": 2, "seat": s, "how": "voted"} for s in out]
    sit.update(
        phase={"period": "day", "number": 2, "stage": stage}, publicLog=log, speechTags=[],
        seats=[{"n": n, "status": "killed" if n == 4 else "alive"} for n in range(1, 11)],
        question=question or {"type": "vote", "text": "В кого голосуете?"},
    )
    raw["topic"] = "raise-all"
    world.update(sheriffChecks=world["sheriffChecks"][:1], donChecks=world["donChecks"][:1], tableFacts=[])
    return raw


FREE = {"type": "free", "text": "Голосуете за подъём?"}


def lift_world():
    return parse_world(day_two([THREE, THREE], question=FREE))


def codes(issues) -> list[str]:
    return [i.code for i in issues]


class SharedCases(unittest.TestCase):
    def test_every_case(self):
        for case in CASES:
            with self.subTest(case["name"]):
                chain = vote_chain(case["rounds"], case["living"], case["liftVoters"])
                got = {
                    "step": chain.step, "index": chain.index, "tied": sorted(chain.tied),
                    "out": sorted(chain.out), "reason": chain.reason,
                }
                self.assertEqual(got, case["expected"])


class Moment(unittest.TestCase):
    def test_all_moments(self):
        for rounds, expected in (
            ([], "vote"), ([THREE], "revote"), ([THREE, THREE], "lift"), ([LEADER], "closed"),
            ([THREE[:1]], "broken"),
        ):
            with self.subTest(expected):
                self.assertEqual(day_moment(parse_world(day_two(rounds, question=FREE))), expected)
        self.assertIsNone(day_moment(parse_world(day_two([], stage="nomination"))))

    def test_revote_narrows_targets(self):
        world = parse_world(day_two([PAIR]))
        self.assertEqual(legal_targets(world), (2, 7))
        self.assertEqual(vote_facts(world), {"kind": "revote", "candidates": [2, 7], "living": 9})
        self.assertEqual(option_range(world), (2, 2))
        self.assertEqual(projection.horizon(world).vote_targets, frozenset({2, 7}))

    def test_moment_reaches_views(self):
        world = lift_world()
        self.assertEqual(views.hero_view(world)["voteMoment"]["votesNeeded"], 5)
        self.assertEqual(views.role_view(world, "mafia")["voteMoment"]["kind"], "lift")

    def test_past_lift_in_seat_context(self):
        world = parse_world(day_two([THREE, THREE], stage="speeches", lift_voters=[1, 3]))
        context = views.seat_context(world)
        self.assertEqual(context["7"]["liftVotes"], [{"day": 2, "by": [1, 3]}])
        self.assertNotIn("liftVotes", context["1"])

    def test_guard_checks_the_moment(self):
        world = lift_world()
        view = views.role_view(world, "mafia")
        del view["voteMoment"]
        with self.assertRaises(SpotgenError):
            seal("mafia", view, world)
        hero = views.hero_view(world)
        hero["voteMoment"] = {**hero["voteMoment"], "votesNeeded": 4}
        with self.assertRaises(SpotgenError):
            seal("player", {"view": hero}, world)


class DayFindings(unittest.TestCase):
    def found(self, raw, final=True):
        return [(f.part, f.code) for f in day_findings(raw["situation"]["publicLog"], 2, final)]

    def test_finished_day(self):
        for name, raw, expected in (
            ("ok", day_two([LEADER], out=[2]), []),
            ("lifted", day_two([THREE, THREE], lift_voters=NINE[:5], out=[2, 7, 8]), []),
            ("no rounds", day_two([]), [("votes", "VOTE_CHAIN")]),
            ("incomplete", day_two([THREE[:1]]), [("votes", "VOTE_CHAIN")]),
            ("revote needed", day_two([THREE]), [("votes", "VOTE_CHAIN")]),
            ("lift unknown", day_two([THREE, THREE]), [("lift", "LIFT_UNKNOWN")]),
            ("lift unknown, tied left", day_two([THREE, THREE], out=[2, 7, 8]), [("lift", "LIFT_UNKNOWN")]),
            ("not nominated", day_two([LEADER], nominees=(2, 7), out=[2]), [("votes", "VOTE_CANDIDATES")]),
            ("not tied", day_two([PAIR, LEADER]), [("votes", "VOTE_CANDIDATES")]),
            ("dead voter", day_two([ballots(s2=[4, 1])]), [("votes", "VOTE_VOTERS")]),
            ("twice", day_two([ballots(s2=[1], s7=[1])]), [("votes", "VOTE_VOTERS")]),
            ("extra round", day_two([LEADER, LEADER], out=[2]), [("votes", "VOTE_CANDIDATES")]),
            ("extra lift", day_two([LEADER], lift_voters=[], out=[2]), [("lift", "LIFT_UNEXPECTED")]),
            ("wrong out", day_two([LEADER], out=[7]), [("eliminated", "VOTED_MISMATCH")]),
        ):
            with self.subTest(name):
                self.assertEqual(self.found(raw), expected)

    def test_round_after_the_end(self):
        again = ballots(s2=[1, 2, 3, 5, 6, 7, 8, 9, 10])
        self.assertEqual(self.found(day_two([LEADER, again], out=[2])), [("votes", "VOTE_EXTRA")])

    def test_decision_day(self):
        self.assertEqual(self.found(day_two([]), final=False), [])
        self.assertEqual(self.found(day_two([THREE]), final=False), [])
        self.assertEqual(self.found(day_two([THREE, THREE]), final=False), [])
        self.assertEqual(self.found(day_two([THREE[:1]]), final=False), [("votes", "VOTE_CHAIN")])
        self.assertEqual(self.found(day_two([LEADER]), final=False), [("votes", "DAY_CLOSED")])


class Preflighting(unittest.TestCase):
    def test_two_targets_pass_one_is_rejected(self):
        two = preflight(parse_world(day_two([], nominees=(2, 7))))
        self.assertEqual((two.errors, two.warnings), ((), ()))
        one = preflight(parse_world(day_two([], nominees=(2,))))
        self.assertIn("TOO_FEW_TARGETS", codes(one.errors))

    def test_tie_with_a_named_leaver_is_an_error(self):
        raw = example("sheriff")
        vote = next(e for e in raw["situation"]["publicLog"] if e["type"] == "vote")
        vote["ballots"] = PAIR
        self.assertIn("VOTE_CHAIN", codes(preflight(parse_world(raw)).errors))

    def test_unrecorded_lift_is_only_a_warning(self):
        raw = day_two([THREE, THREE], question={"type": "check", "text": "Кого проверяете?"})
        raw["situation"]["phase"] = {"period": "night", "number": 2, "stage": "night"}
        pre = preflight(parse_world(raw))
        self.assertEqual(pre.errors, ())
        self.assertIn("LIFT_UNKNOWN", codes(pre.warnings))

    def test_self_target(self):
        alone = preflight(parse_world(day_two([], nominees=(5, 7))))
        self.assertIn("SELF_TARGET", codes(alone.warnings))
        pair = preflight(parse_world(day_two([], nominees=(5, 7, 8))))
        self.assertNotIn("SELF_TARGET", codes(pair.warnings))

    def test_lift_accepts_only_a_free_question(self):
        self.assertIn("QUESTION_UNSUPPORTED", codes(preflight(parse_world(day_two([THREE, THREE]))).errors))
        self.assertTrue(preflight(lift_world()).ok)


class OrdinarySituations(unittest.TestCase):
    HASHES = {
        "peaceful": "27e67fea6231d969", "sheriff": "5da25a6b07c50687",
        "mafia": "44d15fca6d36b193", "don": "b158490385890c2d",
    }

    def test_hashes_and_views_do_not_change(self):
        for name, expected in self.HASHES.items():
            with self.subTest(name):
                world = parse_world(example(name))
                self.assertNotIn("voteMoment", views.hero_view(world))
                self.assertEqual(situation_hash(world), expected)

    def test_default_schemas_and_empty_moment(self):
        behavior = role_schema()["properties"]["perSeat"]["items"]["properties"]["publicBehavior"]
        self.assertEqual(sorted(behavior["properties"]), ["nominate", "stance", "vote"])
        options = player_schema()["properties"]["options"]
        self.assertEqual((options["minItems"], options["maxItems"]), (3, 4))
        self.assertEqual(prompts.moment_block(None, "role"), "")


class FakeKnowledge:
    rules_core = "правила"
    compass = {role: "компас" for role in config.ROLES}

    def references_for(self, role):
        return ()

    def references_index(self, role):
        return ""

    def id_for(self, role):
        return "test"


class StubClient:
    def __init__(self, world, behavior):
        self.world, self.behavior, self.prompts = world, behavior, []

    def call(self, request, check):
        self.prompts.append(request.user)
        role = request.label.removeprefix("role-")
        data = {"winPlan": "план", "perSeat": [
            {"seat": s, "publicBehavior": dict(self.behavior(s)), "privateAction": {}, "reasoning": "р"}
            for s in requested_seats(self.world, role)
        ]}
        issues = check(data)
        if issues:
            raise SpotgenError(*issues)
        return SimpleNamespace(data=data)


def option(option_id: str, label: str) -> dict:
    return {"id": option_id, "action": {"type": "free", "label": label}, "text": f"Текст {label}", "rationale": "р"}


class LiftPipeline(unittest.TestCase):
    """Прогноз подъёма доходит от ролей до игрока и судьи."""

    def forecast(self, behavior):
        world = lift_world()
        client = StubClient(world, behavior)
        decisions = run_roles(world, client, FakeKnowledge())
        self.assertTrue(all("голосование за подъём всех поделивших: места 2, 7, 8" in p for p in client.prompts))
        return world, projection.project(
            {r: [{"seat": e["seat"], **e["publicBehavior"]} for e in d.per_seat] for r, d in decisions.items()},
            world,
        )

    def test_forecast_passes_the_guard(self):
        world, proj = self.forecast(lambda s: {"lift": "for" if s % 2 else "against"})
        self.assertEqual({e["lift"] for e in proj}, {"for", "against"})
        view = views.hero_view(world)
        seal("player", {"view": view, "projection": list(proj)}, world)
        seal("judge", {"view": view, "projection": list(proj), "options": []}, world)

    def test_forecast_without_lift_is_rejected(self):
        for behavior in ({}, {"vote": 7}):
            with self.subTest(behavior), self.assertRaisesRegex(SpotgenError, "PROJECTION"):
                self.forecast(lambda s: behavior)

    def test_player_options(self):
        world = lift_world()
        good = {"chosen": "a", "options": [option("a", "За подъём"), option("b", "Против подъёма")]}
        self.assertEqual(option_issues(good, world), ())
        three = copy.deepcopy(good)
        three["options"].append(option("c", "Воздержаться"))
        self.assertTrue(option_issues(three, world))
        wrong = {"chosen": "a", "options": [option("a", "За подъём"), option("b", "Против")]}
        self.assertTrue(option_issues(wrong, world))

    def test_judges_aggregate(self):
        answers = [
            JudgeAnswer(i, {"a": ("best", "к"), "b": (grade, "к")}, {"principle": "п"}, 2)
            for i, grade in enumerate(("err", "slip", "err"))
        ]
        grades = dict((k, g) for k, g, _ in aggregate(answers, ["a", "b"]).grades)
        self.assertEqual(grades, {"a": "best", "b": "err"})


if __name__ == "__main__":
    unittest.main()
