"""SQLite: one file per workspace.

The connection is the second, independent layer of defense after `sql_guard`: it is opened
read-only (URI `mode=ro`), so even a guard bug can't turn into a write.
A soft timeout is enforced via SQLite's progress handler.
"""

import sqlite3
import sys
import time
from pathlib import Path

from app.databases.base import (
    Database,
    Dialect,
    PreparedQuery,
    QueryResult,
    SchemaColumn,
    SchemaTable,
    is_service_table,
)
from app.errors import AppError, ErrorCode
from app.services.workspace_service import COLUMNS_META_TABLE

_SAMPLE_ROWS = 3

# SQLite has no date type: dates are TEXT, written by ingest_service in one of these formats.
_DAY = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"
_DATE_PATTERNS = {
    "YYYY-MM-DD": _DAY,
    "YYYY-MM-DD HH:MM:SS": f"{_DAY} [0-9][0-9]:[0-9][0-9]:[0-9][0-9]",
}

# Call the timeout check roughly every this many SQLite VM instructions. Small enough to
# catch a runaway query promptly, large enough not to measurably slow queries down.
_PROGRESS_HANDLER_INTERVAL = 1000

# The timeout can't interrupt a single SQLite operation, and one call like
# `randomblob(900000000)` allocates ~900 MB on its own. Capping the size of any one value
# (string, blob or row) makes such queries fail fast instead. Uploads are capped at 50 MB
# per file, so no legitimate cell comes close.
_MAX_VALUE_BYTES = 10 * 1024 * 1024


SQLITE = Dialect(
    name=f"SQLite {sqlite3.sqlite_version}",
    sqlglot_name="sqlite",
    # pragma_* table-valued functions expose the whole schema: `pragma_table_list` lists service
    # tables too, which the AI and users must not see.
    hidden_prefixes=("sqlite_", "pragma_"),
    prompt_rules="""\
- Dates are stored as text, in the format given next to the column; use SQLite date functions \
such as strftime() and date().
- SQLite has no MEDIAN function: number the non-NULL values with ROW_NUMBER(), count them with \
COUNT(*) OVER (), and average the two middle ones (the single middle one if the count is odd).
- SQLite has no quarter function either: the quarter of a date is \
(CAST(strftime('%m', date) AS INTEGER) + 2) / 3, from 1 to 4.""",
)


def is_internal_table(name: str) -> bool:
    """The app's service tables and SQLite's own, such as `sqlite_sequence`."""
    return is_service_table(name) or name.lower().startswith("sqlite_")


class SQLiteDatabase(Database):
    dialect = SQLITE

    def __init__(self, path: Path) -> None:
        self._path = path

    def get_schema(self) -> list[SchemaTable]:
        conn = self._connect()
        try:
            table_names = [
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
                )
                if not is_internal_table(row[0])
            ]
            original_names: dict[tuple[str, str], str] = {
                (table, column): original
                for table, column, original in conn.execute(
                    f"SELECT table_name, column_name, original_name FROM {COLUMNS_META_TABLE}"
                )
            }
            return [_read_table(conn, table, original_names) for table in table_names]
        finally:
            conn.close()

    def execute(self, query: PreparedQuery, *, timeout_seconds: float) -> QueryResult:
        conn = self._connect()
        try:
            conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, _MAX_VALUE_BYTES)
            # The guard already rejects ATTACH; this makes it impossible at the engine level too.
            conn.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
            # By default SQLite reads an unknown column in double quotes as text, so SELECT "Nme"
            # returns the word "Nme" for every row. As an error, it gets the query fixed instead.
            if sys.version_info >= (3, 12):
                conn.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DML, False)
            deadline = time.monotonic() + timeout_seconds
            conn.set_progress_handler(
                lambda: 1 if time.monotonic() > deadline else 0, _PROGRESS_HANDLER_INTERVAL
            )

            cursor = conn.cursor()
            compiled = False
            try:
                # Compiles the query without running it: an error here is about the SQL alone.
                cursor.execute(f"EXPLAIN {query.sql}")
                compiled = True
                cursor.execute(query.sql)
                fetched = cursor.fetchall()
            except sqlite3.OperationalError as exc:
                if "interrupted" in str(exc).lower():
                    raise AppError(ErrorCode.SQL_EXECUTION_ERROR, "Query timed out", 400) from exc
                error = AppError(ErrorCode.SQL_EXECUTION_ERROR, str(exc), 400)
                error.fixable_sql = True
                if compiled:  # it met the data, and may quote it: "bad JSON path: 'Prague'"
                    error.message_for_ai = "The query is valid, but fails on some stored values"
                raise error from exc
            except sqlite3.Error as exc:
                raise AppError(ErrorCode.SQL_EXECUTION_ERROR, str(exc), 400) from exc

            rows = [list(row) for row in fetched[: query.display_limit]]
            return QueryResult(
                sql=query.display_sql,
                columns=[description[0] for description in cursor.description or []],
                rows=rows,
                row_count=len(rows),
                truncated=len(fetched) > query.display_limit,
            )
        finally:
            conn.set_progress_handler(None, 0)
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(f"file:{self._path}?mode=ro", uri=True)


def _read_table(
    conn: sqlite3.Connection, table: str, original_names: dict[tuple[str, str], str]
) -> SchemaTable:
    quoted = _quote(table)
    columns = [
        SchemaColumn(
            name=name,
            original_name=original_names.get((table, name), name),
            type=col_type,
            date_format=_get_date_format(conn, quoted, name) if col_type == "TEXT" else None,
            has_empty=_has_empty(conn, quoted, name),
        )
        for _, name, col_type, *_ in conn.execute(f"PRAGMA table_info({quoted})")
    ]
    row_count = conn.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
    samples = [
        list(row) for row in conn.execute(f"SELECT * FROM {quoted} LIMIT ?", (_SAMPLE_ROWS,))
    ]
    return SchemaTable(name=table, row_count=row_count, columns=columns, sample_rows=samples)


def _get_date_format(conn: sqlite3.Connection, quoted_table: str, column: str) -> str | None:
    """The format shared by all values of a column that holds dates, otherwise None."""
    quoted = _quote(column)
    for date_format, pattern in _DATE_PATTERNS.items():
        # The first check ends at the first other value, so ordinary text costs almost nothing.
        only_dates = conn.execute(
            f"SELECT NOT EXISTS (SELECT 1 FROM {quoted_table} WHERE {quoted} NOT GLOB ?1) "
            f"AND EXISTS (SELECT 1 FROM {quoted_table} WHERE {quoted} GLOB ?1)",
            (pattern,),
        ).fetchone()[0]
        if only_dates:
            return date_format
    return None


def _has_empty(conn: sqlite3.Connection, quoted_table: str, column: str) -> bool:
    query = f"SELECT EXISTS (SELECT 1 FROM {quoted_table} WHERE {_quote(column)} IS NULL)"
    return bool(conn.execute(query).fetchone()[0])


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'
