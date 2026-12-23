"""Проверка голосований одного дня: общая для строгого входа, текста и формы."""
from __future__ import annotations

from dataclasses import dataclass

from .timeline import alive_in_log, leaders, vote_chain


@dataclass(frozen=True)
class DayFinding:
    kind: str  # "gap" | "error"
    part: str  # "votes" | "lift" | "eliminated"
    code: str
    message: str


def seats_text(seats) -> str:
    ordered = [str(s) for s in sorted(seats)]
    return ordered[0] if len(ordered) == 1 else f"{', '.join(ordered[:-1])} и {ordered[-1]}"


def _ballot_errors(rounds, nominated, living, day) -> list[DayFinding]:
    out = []
    allowed = set(nominated)
    for number, ballots in enumerate(rounds, 1):
        where = f"День {day}, круг {number}"
        extra = sorted({b["target"] for b in ballots} - allowed)
        if extra:
            reason = "не выставлены" if number == 1 else "не делили голоса"
            out.append(DayFinding("error", "votes", "VOTE_CANDIDATES", f"{where}: {seats_text(extra)} {reason}"))
        voters = [v for b in ballots for v in b["voters"]]
        gone = sorted(set(voters) - set(living))
        if gone:
            out.append(DayFinding("error", "votes", "VOTE_VOTERS", f"{where}: голосуют выбывшие {seats_text(gone)}"))
        twice = sorted({v for v in voters if voters.count(v) > 1})
        if twice:
            out.append(DayFinding("error", "votes", "VOTE_VOTERS", f"{where}: {seats_text(twice)} голосуют дважды"))
        allowed = set(leaders(ballots))
    return out


def day_findings(log, day: int, final: bool) -> tuple[DayFinding, ...]:
    """`final` — день уже сыгран; иначе это день решения на этапе голосования."""
    events = [e for e in log if e["type"] == "vote" and e["day"] == day]
    rounds = [e["ballots"] for e in events]
    living = alive_in_log(log, day)
    nominated = [e["target"] for e in log if e["type"] == "nomination" and e["day"] == day]
    errors = _ballot_errors(rounds, nominated, living, day)
    if errors:
        return tuple(errors)
    lift_voters = events[-1].get("liftVoters") if events else None
    if lift_voters is not None and set(lift_voters) - set(living):
        return (DayFinding("error", "lift", "VOTE_VOTERS", f"День {day}: за подъём голосуют выбывшие"),)
    chain = vote_chain(rounds, living, lift_voters)
    out = []
    misplaced = any(e.get("liftVoters") is not None for e in events[:-1])
    if misplaced or (lift_voters is not None and chain.reason not in ("lifted", "stayed")):
        out.append(DayFinding(
            "error", "lift", "LIFT_UNEXPECTED",
            f"День {day}: голоса за подъём пишутся только в последнем круге после повторного равенства",
        ))
    if chain.step == "done":
        if chain.index < len(rounds) - 1:
            out.append(DayFinding(
                "error", "votes", "VOTE_EXTRA", f"День {day}: после круга {chain.index + 1} голосование уже окончено",
            ))
        if not final:
            out.append(DayFinding(
                "error", "votes", "DAY_CLOSED", f"День {day} уже решён голосованием: решать нечего",
            ))
    elif chain.step == "round" and chain.index < len(rounds):
        voted = {v for b in rounds[chain.index] for v in b["voters"]}
        absent = ", ".join(str(s) for s in living if s not in voted)
        out.append(DayFinding(
            "gap", "votes", "VOTE_CHAIN", f"День {day}, круг {chain.index + 1}: нет голосов мест {absent}",
        ))
    elif final and chain.step == "round":
        text = f"равенство {seats_text(chain.tied)}: нужно переголосование" if rounds else "нет голосования"
        out.append(DayFinding("gap", "votes", "VOTE_CHAIN", f"День {day}: {text}"))
    elif final:
        out.append(DayFinding(
            "gap", "lift", "LIFT_UNKNOWN",
            f"День {day}: {seats_text(chain.tied)} поделили дважды, голоса за подъём не записаны",
        ))
    if final and chain.step in ("done", "lift"):
        voted_out = {
            e["seat"] for e in log if e["type"] == "eliminated" and e["how"] == "voted" and e["day"] == day
        }
        expected = [set(chain.out)] if chain.step == "done" else [set(), set(chain.tied)]
        if voted_out not in expected:
            out.append(DayFinding(
                "error", "eliminated", "VOTED_MISMATCH", f"День {day}: выбывшие не совпадают с итогом голосования",
            ))
    return tuple(out)
