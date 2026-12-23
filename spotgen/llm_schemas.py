"""Схемы ответов агентов (для --json-schema и повторной проверки)."""
from . import config

JUDGE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["grades", "explanation", "difficulty"],
    "properties": {
        "grades": {
            "type": "array",
            "minItems": 2,
            "maxItems": 5,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "grade", "comment"],
                "properties": {
                    "id": {"type": "string"},
                    "grade": {"enum": list(config.GRADES)},
                    "comment": {"type": "string", "minLength": 1},
                },
            },
        },
        "explanation": {
            "type": "object",
            "additionalProperties": False,
            "required": ["principle"],
            "properties": {
                "principle": {"type": "string", "minLength": 1},
                "calculation": {"type": "string", "minLength": 1},
                "typicalMistake": {"type": "string", "minLength": 1},
            },
        },
        "difficulty": {"type": "integer", "minimum": 1, "maximum": 3},
    },
}

_INT = {"type": ["integer", "null"]}
_STR = {"type": "string", "minLength": 1}
_QUOTE = {"type": "string", "minLength": 1}


def _obj(required: list[str], properties: dict) -> dict:
    return {"type": "object", "required": required, "properties": properties}


NORMALIZER_SCHEMA = _obj(
    ["topic", "phase", "seats", "events", "speechTags", "question", "trueRoles",
     "sheriffChecks", "donChecks", "agreement", "tableFacts", "heroSeat", "criticalRound"],
    {
        "topic": {"type": ["string", "null"]},
        "heroSeat": _INT,
        "criticalRound": {"type": ["boolean", "null"]},
        "phase": {"anyOf": [{"type": "null"}, _obj(["period", "number", "stage"], {
            "period": {"enum": ["day", "night"]}, "number": {"type": "integer"},
            "stage": {"enum": ["speeches", "nomination", "vote", "night", "bestMove"]},
        })]},
        "seats": {"anyOf": [{"type": "null"}, {"type": "array", "items": _obj(["n", "status"], {
            "n": {"type": "integer"}, "status": {"enum": ["alive", "killed", "voted", "removed"]},
            "fouls": _INT,
        })}]},
        "events": {"type": "array", "items": _obj(["type", "quote"], {
            "type": {"enum": ["split", "nomination", "vote", "eliminated", "killed", "miss", "bestMove"]},
            "day": _INT, "night": _INT, "seat": _INT, "by": _INT, "target": _INT,
            "seats": {"type": ["array", "null"], "items": {"type": "integer"}},
            "liftVoters": {"type": ["array", "null"], "items": {"type": "integer"}},
            "liftQuote": {"type": ["string", "null"]},
            "decidedBy": _INT, "how": {"enum": ["voted", "removed", None]},
            "ballots": {"type": ["array", "null"], "items": _obj(["target", "voters"], {
                "target": {"type": "integer"}, "voters": {"type": "array", "items": {"type": "integer"}},
            })},
            "inferred": {"type": ["array", "null"], "items": _obj(["target", "voters"], {
                "target": {"type": "integer"}, "voters": {"type": "array", "items": {"type": "integer"}},
            })},
            "inferredReason": {"type": ["string", "null"]},
            "allTarget": _INT,
            "allExcept": {"type": ["array", "null"], "items": {"type": "integer"}},
            "quote": {"type": ["string", "null"]},
        })},
        "speechTags": {"type": "array", "items": _obj(["day", "speaker", "tag"], {
            "day": {"type": "integer"}, "speaker": {"type": "integer"}, "tag": _STR,
            "args": {"type": ["array", "null"], "items": {"type": "integer"}},
        })},
        "question": {"anyOf": [{"type": "null"}, _obj(["type", "text"], {
            "type": {"enum": ["vote", "nominate", "shoot", "check", "bestMove", "free"]},
            "text": _STR, "hint": {"type": ["string", "null"]},
            "focusSeats": {"type": ["array", "null"], "items": {"type": "integer"}},
        })]},
        "trueRoles": {"type": "array", "items": _obj(["seat", "role", "quote"], {
            "seat": {"type": "integer"}, "role": {"enum": ["mafia", "don", "sheriff"]}, "quote": _QUOTE,
        })},
        "sheriffChecks": {"type": "array", "items": _obj(["night", "seat", "result", "quote"], {
            "night": {"type": "integer"}, "seat": _INT, "result": {"enum": ["red", "black"]}, "quote": _QUOTE,
        })},
        "donChecks": {"type": "array", "items": _obj(["night", "seat", "result", "quote"], {
            "night": {"type": "integer"}, "seat": _INT,
            "result": {"enum": ["sheriff", "notSheriff"]}, "quote": _QUOTE,
        })},
        "agreement": {"type": "array", "items": _obj(["night", "seat", "quote"], {
            "night": {"type": "integer"}, "seat": _INT, "quote": _QUOTE,
        })},
        "tableFacts": {"type": "array", "items": _obj(["text", "quote"], {"text": _STR, "quote": _QUOTE})},
    },
)


def role_schema(lift: bool = False) -> dict:
    behavior = _obj([], {
        "nominate": _INT, "vote": _INT,
        "stance": {"type": "array", "items": _obj(["tag", "seat"], {
            "tag": {"enum": ["accuses", "defends"]}, "seat": {"type": "integer"},
        })},
        **({"lift": {"enum": ["for", "against", None]}} if lift else {}),
    })
    private = _obj([], {"shoot": _INT, "check": _INT, "claim": {"type": ["boolean", "null"]}})
    return _obj(["perSeat", "winPlan"], {
        "perSeat": {"type": "array", "items": _obj(
            ["seat", "publicBehavior", "privateAction", "reasoning"],
            {"seat": {"type": "integer"}, "publicBehavior": behavior, "privateAction": private,
             "reasoning": _STR},
        )},
        "winPlan": _STR,
    })


def player_schema(least: int = 3, most: int = 4) -> dict:
    return _obj(["analysis", "winPlan", "chosen", "options"], {
        "analysis": _STR,
        "winPlan": _STR,
        "chosen": _STR,
        "options": {"type": "array", "minItems": least, "maxItems": most, "items": _obj(
            ["id", "action", "text", "rationale"],
            {
                "id": _STR,
                "action": _obj(["type"], {
                    "type": {"enum": ["vote", "nominate", "shoot", "check", "free"]},
                    "target": _INT, "label": {"type": ["string", "null"]},
                }),
                "text": _STR, "rationale": _STR,
            },
        )},
    })


REWRITE_SCHEMA = _obj(["answer"], {"answer": {"type": "string"}})

REFERENCE_GRADES = ("лучший", "хороший", "нормальный")
FEEDBACK_SCHEMA = _obj(["status"], {
    "status": {"enum": ["ok", "clarify"]},
    "questions": {"type": "array", "maxItems": 3, "items": _STR},
    "title": _STR,
    "situation": _STR,
    "signs": {"type": "array", "items": _STR},
    "principle": _STR,
    "reasoning": _STR,
    "options": {"type": "array", "items": _obj(["action", "grade", "comment"], {
        "action": _STR, "target": _INT, "grade": {"enum": list(REFERENCE_GRADES)}, "comment": _STR,
    })},
    "mistakes": {"type": "array", "items": _obj(["action", "comment"], {"action": _STR, "comment": _STR})},
})
