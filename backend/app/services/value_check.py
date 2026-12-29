"""Compare the values in a query with the ones that are stored.

The AI never sees the data, so it can write `status = 'canceled'` where the table says
"Cancelled". Such a query runs without an error and answers 0. All of this runs on our side:

- `align_values` corrects what is only written differently: case, accents, spaces, `-` and `_`.
- `find_unmatched` finds the comparisons that still no row meets.
"""

import difflib
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.optimizer.scope import Scope, traverse_scope

from app.databases.base import Database, SchemaColumn, SchemaTable
from app.errors import AppError
from app.services.query_service import run_query

_COMPARISONS = (exp.EQ, exp.NEQ, exp.In, exp.Like, exp.ILike)
_MAX_CHECKS = 12  # every check reads a table once
_MAX_DISTINCT_VALUES = 20_000
_MAX_LISTED_VALUES = 8


_CASES = {exp.Lower: str.lower, exp.Upper: str.upper}


@dataclass(frozen=True)
class UnmatchedCondition:
    table: str
    column: str
    condition: str  # as written in the query
    values: tuple[str, ...]  # what the query looked for


def align_values(
    database: Database, schema: list[SchemaTable], sql: str, *, timeout_seconds: float
) -> str:
    """The same query with values spelled like the stored ones; unchanged if there is nothing to do.

    `type = 'Sick leave'` becomes `type = 'SICK_LEAVE'`. If the data itself is inconsistent
    ("Prague" and "prague"), the condition accepts all spellings.
    """
    dialect = database.dialect.sqlglot_name
    tables = {table.name.lower(): table for table in schema}
    changed = False
    try:
        statement = sqlglot.parse_one(sql, read=dialect)
        found = [
            (comparison, *target)
            for scope in traverse_scope(statement)
            for comparison in scope.find_all(exp.EQ, exp.NEQ, exp.In)
            if (target := _get_target(comparison, scope, tables))
        ][:_MAX_CHECKS]
    except sqlglot.errors.SqlglotError:
        return sql

    spellings: dict[tuple[str, str], dict[str, list[str]]] = {}
    for comparison, table, column in found:
        case = _CASES.get(type(comparison.this))
        wrapped = comparison.this.this if case else comparison.this
        old = comparison.expressions or [comparison.expression]
        if column.type != "TEXT" or not isinstance(wrapped, exp.Column):
            continue
        if not all(isinstance(value, exp.Literal) and value.is_string for value in old):
            continue
        key = (table.name, column.name)
        if key not in spellings:
            spellings[key] = defaultdict(list)
            for value in _get_values(database, *key, timeout_seconds=timeout_seconds):
                spellings[key][_simplify(value)].append(value)

        new: list[str] = []
        for value in old:
            stored = spellings[key].get(_simplify(value.name), [value.name])
            new.extend(case(spelling) if case else spelling for spelling in stored)
        new = list(dict.fromkeys(new))
        if set(new) == {value.name for value in old}:
            continue
        changed = True
        literals = [exp.Literal.string(value) for value in new]
        if isinstance(comparison, exp.In):
            comparison.set("expressions", literals)
        elif len(literals) == 1:
            comparison.set("expression", literals[0])
        else:
            accepted: exp.Expression = exp.In(this=comparison.this.copy(), expressions=literals)
            negated = isinstance(comparison, exp.NEQ)
            comparison.replace(exp.Not(this=accepted) if negated else accepted)
    return statement.sql(dialect=dialect) if changed else sql


def find_unmatched(
    database: Database, schema: list[SchemaTable], sql: str, *, timeout_seconds: float
) -> list[UnmatchedCondition]:
    """Conditions of a valid query that no row meets. Alternatives (OR) count as one condition."""
    dialect = database.dialect.sqlglot_name
    tables = {table.name.lower(): table for table in schema}

    def has_match(comparison: exp.Expression, table: SchemaTable) -> bool:
        condition = comparison.copy()
        if isinstance(condition, exp.NEQ):  # nothing to leave out is as suspicious
            condition = exp.EQ(this=condition.this, expression=condition.expression)
        for column in condition.find_all(exp.Column):
            column.set("table", None)
        source = exp.to_identifier(table.name, quoted=True)
        probe = exp.select("1").from_(exp.Table(this=source)).where(condition).limit(1)
        try:
            result = run_query(
                database, probe.sql(dialect=dialect), max_rows=1, timeout_seconds=timeout_seconds
            )
        except AppError:
            return True  # unknown: better to say nothing
        return result.row_count > 0

    try:
        statement = sqlglot.parse_one(sql, read=dialect)
        found = [
            (comparison, *target)
            for scope in traverse_scope(statement)
            for comparison in scope.find_all(*_COMPARISONS)
            if (target := _get_target(comparison, scope, tables))
        ][:_MAX_CHECKS]
    except sqlglot.errors.SqlglotError:
        return []

    matched = {id(comparison): has_match(comparison, table) for comparison, table, _ in found}
    unmatched = {}
    for comparison, table, column in found:
        alternatives = _outermost_or(comparison)
        if any(matched.get(id(other)) for other in alternatives.find_all(*_COMPARISONS)):
            continue
        if alternatives is not comparison and alternatives.find(exp.Is):  # ... OR x IS NULL
            continue
        result = UnmatchedCondition(
            table=table.name,
            column=column.name,
            condition=comparison.sql(dialect=dialect),
            values=tuple(literal.name for literal in comparison.find_all(exp.Literal)),
        )
        unmatched[result.condition] = result
    return list(unmatched.values())


def describe_for_user(
    database: Database, unmatched: UnmatchedCondition, *, timeout_seconds: float
) -> str:
    """What to tell the user, with the values the column does have. Never sent to the AI."""
    looked_for = " or ".join(f'"{value.strip("%")}"' for value in unmatched.values[:3])
    message = f"No row has {looked_for} in {unmatched.column}."
    stored = _get_values(
        database, unmatched.table, unmatched.column, timeout_seconds=timeout_seconds
    )
    if 0 < len(stored) <= _MAX_LISTED_VALUES:
        return f"{message} It has: {', '.join(stored)}."
    close = _closest(unmatched.values, stored)
    return f'{message} Did you mean "{close}"?' if close else message


def _get_values(
    database: Database, table: str, column: str, *, timeout_seconds: float
) -> list[str]:
    """The distinct values of a column as text, sorted; [] if they can't be read in time."""
    source, name = exp.to_identifier(table, quoted=True), exp.to_identifier(column, quoted=True)
    query = exp.select(exp.column(name)).distinct().from_(exp.Table(this=source))
    try:
        result = run_query(
            database,
            query.sql(dialect=database.dialect.sqlglot_name),
            max_rows=_MAX_DISTINCT_VALUES,
            timeout_seconds=timeout_seconds,
        )
    except AppError:
        return []
    values = [value for [value] in result.rows if value is not None]
    if all(isinstance(value, (int, float)) for value in values):
        values.sort()
    return (
        [str(value) for value in values]
        if values and not isinstance(values[0], str)
        else sorted(values)
    )


def _closest(values: tuple[str, ...], stored: list[str]) -> str | None:
    by_key = {_simplify(value): value for value in stored}
    for value in values:
        if keys := difflib.get_close_matches(_simplify(value), by_key, n=1, cutoff=0.75):
            return by_key[keys[0]]
    return None


def _simplify(value: str) -> str:
    """The same for values that differ only in case, accents, spaces, hyphens and underscores.

    Other symbols count, or "C" would be "C++".
    """
    plain = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode() or value
    return re.sub(r"(?<=\w)[\s_-]+(?=\w)", " ", plain.replace("_", " ")).strip().casefold()


def _outermost_or(comparison: exp.Expression) -> exp.Expression:
    node = top = comparison
    while isinstance(node.parent, (exp.Or, exp.Paren)):
        node = node.parent
        if isinstance(node, exp.Or):
            top = node
    return top


def _get_target(
    comparison: exp.Expression, scope: Scope, tables: dict[str, SchemaTable]
) -> tuple[SchemaTable, SchemaColumn] | None:
    """The one stored column that is compared with values, or None if it is anything else."""
    if isinstance(comparison.parent, exp.Escape) or comparison.args.get("query"):
        return None
    if comparison.find(exp.AggFunc, exp.Window, exp.Select):
        return None
    columns = list(comparison.find_all(exp.Column))
    literals = list(comparison.find_all(exp.Literal))
    if len(columns) != 1 or not literals:
        return None
    # The column may be wrapped, as in LOWER(city), but has to be on the left alone.
    if comparison.this.find(exp.Column) is None:
        return None

    target = _resolve(columns[0], scope, tables)
    if target is None:
        return None
    _, column = target
    if column.date_format:  # a period without any rows is an answer, not a misspelling
        return None
    is_text = any(literal.is_string for literal in literals)
    if not is_text and column.type != "TEXT" and any(lit.name != "0" for lit in literals):
        return None  # a number that isn't there; 0 is worth a look, it is often an empty cell
    return target


def _resolve(
    column: exp.Column, scope: Scope, tables: dict[str, SchemaTable]
) -> tuple[SchemaTable, SchemaColumn] | None:
    candidates = [
        (table, schema_column)
        for alias, source in _stored_tables(scope)
        if not column.table or column.table.lower() == alias.lower()
        if (table := tables.get(source.name.lower()))
        for schema_column in table.columns
        if schema_column.name.lower() == column.name.lower()
    ]
    return candidates[0] if len(candidates) == 1 else None


def _stored_tables(scope: Scope) -> Iterator[tuple[str, exp.Table]]:
    for alias, source in scope.sources.items():
        if isinstance(source, exp.Table):
            yield alias, source
