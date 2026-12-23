"""Константы инструмента: пути, модели, лимиты."""
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parent.parent
ROOT = TOOL_DIR.parent.parent
CONTENT_DIR = ROOT / "content"
SPOTS_DIR = CONTENT_DIR / "spots"
SCHEMA_FILE = CONTENT_DIR / "schema" / "spot.schema.json"
TOPICS_FILE = CONTENT_DIR / "topics.json"
TAGS_FILE = CONTENT_DIR / "tags.json"
RULESET_FILE = CONTENT_DIR / "rulesets" / "fiim.json"
KNOWLEDGE_DIR = TOOL_DIR / "knowledge"
STANDARDS_DIR = KNOWLEDGE_DIR / "standards"
REFERENCES_DIR = KNOWLEDGE_DIR / "references"
COMPASS_DIR = TOOL_DIR / "spotgen" / "compass"
PROMPTS_DIR = TOOL_DIR / "spotgen" / "prompts"
RUNS_DIR = TOOL_DIR / "runs"
RULES_PDF = ROOT / "docs" / "Official rulls of Mafia.pdf"
BOOK_PDF = ROOT / "docs" / "mafia-v-stile-dzen.pdf"
UI_DIR = TOOL_DIR / "ui"
SITE_CSS_DIR = ROOT / "web" / "css"
SITE_FONTS_DIR = ROOT / "web" / "fonts"
SITE_STYLES = ("tokens.css", "fonts.css")

MODEL_NORMALIZER = "haiku"
MODEL_ROLE = "haiku"
MODEL_PLAYER = "sonnet"
MODEL_JUDGE = "sonnet"
MODEL_FEEDBACK = "sonnet"

MAX_PARALLEL = 3
CALL_TIMEOUT_S = 300
RATE_LIMIT_PAUSE_S = 60
MAX_ATTEMPTS = 2
MAX_INPUT_BYTES = 65536
JUDGE_SAMPLES = 3
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8765
TOKEN_HEADER = "X-Spotgen-Token"
MAX_BODY_BYTES = 2 * MAX_INPUT_BYTES  # текст до MAX_INPUT_BYTES плюс экранирование JSON
CALL_BUDGET_USD: float | None = 2.0  # флаг работает с подпиской, считает по прайс-листу

ISOLATION_FLAGS = (
    "--safe-mode",
    "--restricted",
    "--setting-sources", "local",
    "--strict-mcp-config",
    "--disable-slash-commands",
)
# Встроенные элементы события init (наблюдались на claude 2.1.353): плагины с
# path "builtin" допускаются по признаку, агенты — по этому списку.
INIT_ALLOWED: frozenset[str] = frozenset(
    {"claude", "Explore", "general-purpose", "Plan", "web-fetch"}
)
# Порог входных токенов минимального вызова. Заполняется по двум наблюдаемым
# значениям: с ISOLATION_FLAGS и без них.
MAX_BASELINE_TOKENS = 10000  # наблюдалось: 3453 с флагами, 26323 без

ROLES = ("peaceful", "sheriff", "mafia", "don")
GRADES = ("best", "ok", "slip", "err", "blunder")
