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
