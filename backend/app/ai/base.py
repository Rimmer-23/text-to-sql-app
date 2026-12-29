"""Provider-agnostic interface for turning a question into SQL and inventing sample data.

A provider only implements `complete` (one prompt in, raw text out); building the prompt and
cleaning up the answer are shared, so adding a provider is a few lines.
The returned SQL is still untrusted: callers must run it through `sql_guard`.
"""

import re
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass

from app.ai.prompts import (
    SAMPLE_DATA_PROMPT,
    PastQuestion,
    build_fix_prompt,
    build_match_prompt,
    build_sample_data_prompt,
    build_system_prompt,
    build_user_prompt,
)
from app.databases.base import Dialect, SchemaTable
from app.errors import AppError, ErrorCode

# The prompt asks the model to start its answer with this when the data can't answer the
# question, so the user sees the reason instead of the result of a made-up query.
CANNOT_ANSWER_MARKER = "CANNOT_ANSWER"

# On its own line after the query. Optional: a model that skips it has still answered.
_EXPLANATION = re.compile(r"^[ \t]*(?:--[ \t]*)?EXPLANATION:(.*)\Z", re.MULTILINE | re.DOTALL)
_MAX_EXPLANATION_CHARS = 500

_FENCED_BLOCK = re.compile(r"```[A-Za-z]*\s*(.*?)```", re.DOTALL)
_OPENING_FENCE = re.compile(r"^```[A-Za-z]*\s*")


@dataclass(frozen=True)
class GeneratedQuery:
    sql: str
    explanation: str | None = None  # what the query does, in plain words; written by the model


class AIProvider(ABC):
    last_tokens: tuple[int, int] = (0, 0)  # sent, received in the latest request; for evals

    def generate_sql(
        self,
        dialect: Dialect,
        schema: list[SchemaTable],
        question: str,
        history: Sequence[PastQuestion] = (),
    ) -> GeneratedQuery:
        prompt = build_user_prompt(schema, question, history)
        return parse_answer(self.complete(build_system_prompt(dialect), prompt))

    def fix_sql(
        self,
        dialect: Dialect,
        schema: list[SchemaTable],
        question: str,
        failed_sql: str,
        error: str,
        history: Sequence[PastQuestion] = (),
    ) -> GeneratedQuery:
        prompt = build_fix_prompt(schema, question, failed_sql, error, history)
        return parse_answer(self.complete(build_system_prompt(dialect), prompt))

    def match_values(
        self,
        dialect: Dialect,
        schema: list[SchemaTable],
        question: str,
        sql: str,
        conditions: Sequence[str],
        history: Sequence[PastQuestion] = (),
    ) -> GeneratedQuery:
        """Another query for the question, after no row met some conditions of the first."""
        prompt = build_match_prompt(schema, question, sql, conditions, history)
        return parse_answer(self.complete(build_system_prompt(dialect), prompt))

    def design_sample_data(self, place: str, activity: str) -> str:
        """A recipe for sample tables that combine two ideas; see sample_data_service."""
        return self.complete(SAMPLE_DATA_PROMPT, build_sample_data_prompt(place, activity))

    @abstractmethod
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        """Send one prompt to the model and return its raw text answer.

        Must raise AppError(AI_ERROR) on any provider failure.
        """


def parse_answer(raw: str) -> GeneratedQuery:
    """Split the model's answer into the query and its explanation."""
    match = _EXPLANATION.search(raw)
    if match is None:
        return GeneratedQuery(extract_sql(raw))
    text = " ".join(match.group(1).replace("```", " ").split())
    return GeneratedQuery(extract_sql(raw[: match.start()]), text[:_MAX_EXPLANATION_CHARS] or None)


def extract_sql(raw: str) -> str:
    """Strip markdown fences the model may add despite the prompt; surface CANNOT_ANSWER."""
    text = raw.strip()
    fenced = _FENCED_BLOCK.search(text)
    if fenced:
        text = fenced.group(1)
    else:  # an opening fence the model never closed
        text = _OPENING_FENCE.sub("", text).removesuffix("```")
    text = text.strip()

    if text.upper().startswith(CANNOT_ANSWER_MARKER):
        reason = text[len(CANNOT_ANSWER_MARKER) :].lstrip(" :-").strip()
        raise AppError(
            ErrorCode.AI_ERROR,
            reason or "The question can't be answered from the uploaded data",
            422,
        )
    if not text:
        raise AppError(ErrorCode.AI_ERROR, "AI returned an empty answer", 502)
    return text
