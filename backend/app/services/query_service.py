"""Execute AI-generated SQL safely. Nothing else may pass a query to a database.

Two independent layers of defense:
1. `sql_guard` only lets a single read-only SELECT through, with a row limit enforced.
2. The database runs it on a read-only connection with a timeout (see `app/databases`).
"""

from app.databases.base import Database, QueryResult
from app.services.sql_guard import validate_and_prepare


def run_query(
    database: Database, sql: str, *, max_rows: int, timeout_seconds: float
) -> QueryResult:
    prepared = validate_and_prepare(sql, max_rows, database.dialect)
    return database.execute(prepared, timeout_seconds=timeout_seconds)
