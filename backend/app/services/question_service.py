"""Answer a question: the AI writes SQL, `query_service` checks and runs it.

If the query is broken (bad syntax, a column that doesn't exist), the AI gets one chance to fix
it. Its second answer goes through exactly the same checks as the first.
"""

from collections.abc import Sequence
from dataclasses import replace

from app.ai.base import AIProvider, GeneratedQuery
from app.ai.prompts import PastQuestion
from app.databases.base import Database, QueryResult, SchemaTable
from app.errors import AppError
from app.services import query_service

# What the AI provider raises when the model says the data can't answer the question.
_CANNOT_ANSWER_STATUS = 422


def answer_question(
    ai: AIProvider,
    database: Database,
    schema: list[SchemaTable],
    question: str,
    *,
    history: Sequence[PastQuestion] = (),
    max_rows: int,
    timeout_seconds: float,
) -> QueryResult:
    def run(query: GeneratedQuery) -> QueryResult:
        try:
            result = query_service.run_query(
                database, query.sql, max_rows=max_rows, timeout_seconds=timeout_seconds
            )
            return replace(result, explanation=query.explanation)
        except AppError as exc:
            exc.sql = query.sql  # show the user what the AI wrote when it is blocked or fails
            raise

    query = ai.generate_sql(database.dialect, schema, question, history)
    try:
        return run(query)
    except AppError as failure:
        if not failure.fixable_sql:
            raise
        reason = failure.message_for_ai or failure.message
        try:
            fixed = ai.fix_sql(database.dialect, schema, question, query.sql, reason, history)
        except AppError as exc:
            if exc.status_code == _CANNOT_ANSWER_STATUS:
                raise  # the model's reason says more than the SQL error
            raise failure from exc  # AI unavailable: the SQL error is what the user can act on
    return run(fixed)
