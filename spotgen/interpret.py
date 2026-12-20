"""Свободный ответ автора в диалоге -> строгий формат вопроса (через claude, без инструментов)."""
from __future__ import annotations

from typing import Callable

from . import config
from .knowledge import empty_dir
from .llm import LlmClient, LlmRequest
from .llm_schemas import REWRITE_SCHEMA

SYSTEM = "Ты переводишь свободный ответ автора в строгий формат. Не придумывай фактов."
MAX_ANSWER_CHARS = 1000
MAX_CALLS = 20

PROMPT = """Диалог задал автору вопрос, и автор ответил обычным текстом.
Переведи ответ в строгий формат, который ждёт программа.

Вопрос:
{question}

Пример строгого формата:
{example}

Исходное описание ситуации (для контекста):
<данные имя="source">
{source}
</данные>

Ответ автора:
<данные имя="answer">
{answer}
</данные>

Правила:
- Используй только то, что сказал автор, и то, что однозначно следует из описания ситуации.
- Если из ответа нельзя собрать строгий ответ, верни пустую строку в `answer`.
- Слова-значения пиши ровно как в примере (например `notSheriff` одним словом, `red`, `black`).
- Верни только строку в строгом формате, без пояснений."""

Interpreter = Callable[[str, str, str], str]


def make_interpreter(client: LlmClient, source: str) -> Interpreter:
    def interpret(question: str, example: str, answer: str) -> str:
        user = PROMPT.format(
            question=question, example=example, source=source, answer=answer[:MAX_ANSWER_CHARS]
        )
        with empty_dir() as cwd:
            request = LlmRequest(
                "interpret", config.MODEL_NORMALIZER, SYSTEM, user, REWRITE_SCHEMA, cwd
            )
            return client.call(request).data["answer"].strip()

    return interpret
