"""What the app needs from a database that holds the user's tables.

Everything specific to one engine (reading the schema, a safe connection, its errors) lives in
the implementation, so supporting another database means adding one module next to `sqlite.py`.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, ClassVar


@dataclass(frozen=True)
class Dialect:
    """How one engine's SQL differs, for the guard and for the prompt."""

    name: str  # with the version: what the AI is told about the database
    sqlglot_name: str
    # Tables and functions, in lower case, that expose the engine's own catalog. Service tables
    # of this app (prefix `_`) are hidden in every dialect, see is_service_table.
    hidden_prefixes: tuple[str, ...]
    prompt_rules: str  # lines for the prompt's list of rules


@dataclass
class SchemaColumn:
    name: str
    original_name: str
    type: str
    date_format: str | None = None  # such as YYYY-MM-DD, if the column holds dates as text
    has_empty: bool = False


@dataclass
class SchemaTable:
    name: str
    row_count: int
    columns: list[SchemaColumn]
    sample_rows: list[list[Any]]


@dataclass
class PreparedQuery:
    """A query that passed `sql_guard`, the only place that makes these."""

    # Executed: carries the probe limit (one row more than displayed, see sql_guard).
    sql: str
    # Shown to the user: the same query with the limit they actually get, laid out on lines.
    display_sql: str
    # Rows beyond this count were cut off by our policy limit, not asked for by the query
    # itself, so the caller should report them as truncated.
    display_limit: int


@dataclass
class QueryResult:
    sql: str
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool
    # The rest is set by question_service.
    explanation: str | None = None  # by the AI: only it knows what the query meant
    notes: list[str] = field(default_factory=list)  # about values that were not found
    # The query as the AI wrote it, if `sql` has values corrected from the user's tables. Later
    # questions in the chat send this one to the AI, which must not see those values.
    ai_sql: str | None = None


def is_service_table(name: str) -> bool:
    """Tables the app keeps for itself: never shown to the user or the AI, never queried."""
    return name.startswith("_")


class Database(ABC):
    dialect: ClassVar[Dialect]

    @abstractmethod
    def get_schema(self) -> list[SchemaTable]:
        """User tables with columns, types, original column names, row count and sample rows.

        Service tables (prefix `_`) are never included.
        """

    @abstractmethod
    def execute(self, query: PreparedQuery, *, timeout_seconds: float) -> QueryResult:
        """Run a checked query on a connection that can't write, whatever the query says.

        Must raise AppError(SQL_EXECUTION_ERROR) when it fails or takes longer than the timeout.
        """
