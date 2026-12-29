import sqlglot
from sqlglot import exp

from app.databases.base import Database, SchemaTable
from app.errors import AppError, ErrorCode


def get_schema_to_query(database: Database) -> list[SchemaTable]:
    """The schema for a question; without any tables there is nothing to ask the AI about."""
    tables = database.get_schema()
    if not tables:
        raise AppError(
            ErrorCode.INVALID_REQUEST, "Upload at least one file before asking questions", 400
        )
    return tables


def use_column_names(database: Database, schema: list[SchemaTable], sql: str) -> str:
    """Replace headers of the uploaded file, which the AI sometimes uses, with column names.

    `"Unit Price ($)"` becomes `unit_price`. Without this the query fails, and fixing it costs
    another request.
    """
    columns = [column for table in schema for column in table.columns]
    known = {column.name.lower() for column in columns}
    names: dict[str, set[str]] = {}
    for column in columns:
        if column.original_name.lower() not in known:
            names.setdefault(column.original_name.lower(), set()).add(column.name)

    dialect = database.dialect.sqlglot_name
    try:
        statement = sqlglot.parse_one(sql, read=dialect)
    except sqlglot.errors.SqlglotError:
        return sql  # reported when the query is checked
    aliases = {alias.alias.lower() for alias in statement.find_all(exp.Alias)}
    changed = False
    for reference in list(statement.find_all(exp.Column)):
        candidates = names.get(reference.name.lower(), set())
        if len(candidates) == 1 and reference.name.lower() not in aliases:
            reference.set("this", exp.to_identifier(*candidates))
            changed = True
    return statement.sql(dialect=dialect) if changed else sql
