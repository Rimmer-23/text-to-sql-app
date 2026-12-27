import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.errors import AppError, ErrorCode
from app.services.workspace_service import COLUMNS_META_TABLE

SAMPLE_ROWS = 3

# A text column with a few short, repeating values (a status, a category) is listed in full:
# three sample rows rarely show every value, and the AI would guess the spelling of the rest.
MAX_LISTED_VALUES = 20
MAX_LISTED_VALUE_CHARS = 80


@dataclass
class SchemaColumn:
    name: str
    original_name: str
    type: str
    values: list[str] = field(default_factory=list)  # all distinct values; empty = not listed


@dataclass
class SchemaTable:
    name: str
    row_count: int
    columns: list[SchemaColumn]
    sample_rows: list[list[Any]]


def is_service_table(name: str) -> bool:
    return name.startswith("_") or name.lower().startswith("sqlite_")


def get_schema(db_path: Path, sample_rows: int = SAMPLE_ROWS) -> list[SchemaTable]:
    """User tables with columns, types, original column names, row count and sample rows.

    Service tables (prefix `_`) are never included — this schema is also what the AI sees.
    """
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        table_names = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
            )
            if not is_service_table(row[0])
        ]

        original_names: dict[tuple[str, str], str] = {
            (table, column): original
            for table, column, original in conn.execute(
                f"SELECT table_name, column_name, original_name FROM {COLUMNS_META_TABLE}"
            )
        }

        tables = []
        for table in table_names:
            quoted = _quote(table)
            columns = [
                SchemaColumn(
                    name=name,
                    original_name=original_names.get((table, name), name),
                    type=col_type,
                    values=_get_listed_values(conn, quoted, name) if col_type == "TEXT" else [],
                )
                for _, name, col_type, *_ in conn.execute(f"PRAGMA table_info({quoted})")
            ]
            row_count = conn.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
            samples = [
                list(row) for row in conn.execute(f"SELECT * FROM {quoted} LIMIT ?", (sample_rows,))
            ]
            tables.append(
                SchemaTable(name=table, row_count=row_count, columns=columns, sample_rows=samples)
            )
        return tables
    finally:
        conn.close()


def get_schema_to_query(db_path: Path) -> list[SchemaTable]:
    """The schema for a question; without any tables there is nothing to ask the AI about."""
    tables = get_schema(db_path)
    if not tables:
        raise AppError(
            ErrorCode.INVALID_REQUEST, "Upload at least one file before asking questions", 400
        )
    return tables


def _get_listed_values(conn: sqlite3.Connection, quoted_table: str, column: str) -> list[str]:
    """All values of a category-like column, or [] if it holds names, IDs or free text."""
    quoted = _quote(column)
    values = [
        row[0]
        for row in conn.execute(
            f"SELECT DISTINCT {quoted} FROM {quoted_table} WHERE {quoted} IS NOT NULL LIMIT ?",
            (MAX_LISTED_VALUES + 1,),
        )
    ]
    if len(values) > MAX_LISTED_VALUES or any(len(v) > MAX_LISTED_VALUE_CHARS for v in values):
        return []
    # In a small table, names and emails are few as well, but they don't repeat.
    filled = conn.execute(f"SELECT COUNT({quoted}) FROM {quoted_table}").fetchone()[0]
    return sorted(values) if filled >= 2 * len(values) else []


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'
