"""Answer a question: the AI writes SQL, `query_service` checks and runs it.

The AI gets one more request when the first query is broken (bad syntax, a column that doesn't
exist), or when it looks for a value that no row has. The second answer goes through exactly the
same checks as the first.
"""

from collections.abc import Sequence
from dataclasses import replace

from app.ai.base import AIProvider, GeneratedQuery
from app.ai.prompts import PastQuestion
from app.databases.base import Database, QueryResult, SchemaTable
from app.errors import AppError
from app.services import query_service, schema_service, value_check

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
    def with_column_names(query: GeneratedQuery) -> GeneratedQuery:
        return replace(query, sql=schema_service.use_column_names(database, schema, query.sql))

    def run(query: GeneratedQuery) -> QueryResult:
        try:
            sql = value_check.align_values(
                database, schema, query.sql, timeout_seconds=timeout_seconds
            )
            result = query_service.run_query(
                database, sql, max_rows=max_rows, timeout_seconds=timeout_seconds
            )
        except AppError as exc:
            exc.sql = query.sql  # show the user what the AI wrote when it is blocked or fails
            raise
        return replace(
            result, explanation=query.explanation, ai_sql=query.sql if sql != query.sql else None
        )

    def find_unmatched(result: QueryResult) -> list[value_check.UnmatchedCondition]:
        return value_check.find_unmatched(
            database, schema, result.sql, timeout_seconds=timeout_seconds
        )

    query = with_column_names(ai.generate_sql(database.dialect, schema, question, history))
    try:
        result = run(query)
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
        result = run(with_column_names(fixed))
        unmatched = find_unmatched(result)
    else:
        unmatched = find_unmatched(result)
        if unmatched:
            conditions = [item.condition for item in unmatched]
            try:
                other = ai.match_values(
                    database.dialect, schema, question, query.sql, conditions, history
                )
                second = run(with_column_names(other))
                still_unmatched = find_unmatched(second)
                if len(still_unmatched) < len(unmatched):
                    result, unmatched = second, still_unmatched
            except AppError:
                pass  # the first query is valid, and the notes say what it didn't find

    notes = [
        value_check.describe_for_user(database, item, timeout_seconds=timeout_seconds)
        for item in unmatched
    ]
    return replace(result, notes=notes)
