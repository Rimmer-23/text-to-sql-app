from typing import Annotated, Any

from pydantic import BaseModel, StringConstraints


class HealthResponse(BaseModel):
    status: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    sql: str | None = None  # only for SQL_NOT_ALLOWED / SQL_EXECUTION_ERROR


class ErrorResponse(BaseModel):
    error: ErrorDetail


class WorkspaceCreated(BaseModel):
    workspace_id: str


class ColumnInfo(BaseModel):
    name: str
    original_name: str
    type: str


class UploadedTable(BaseModel):
    name: str
    source_file: str
    row_count: int
    columns: list[ColumnInfo]


class UploadResponse(BaseModel):
    tables: list[UploadedTable]


class SampleDataResponse(UploadResponse):
    topic: str


class TableSchema(BaseModel):
    name: str
    row_count: int
    columns: list[ColumnInfo]
    sample_rows: list[list[Any]]


class SchemaResponse(BaseModel):
    workspace_id: str
    tables: list[TableSchema]


class QueryRequest(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]


class QueryResponse(BaseModel):
    sql: str
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool
    explanation: str | None = None  # by the AI, in plain words; missing in older chats
    notes: list[str] = []  # values the question asks about that the data doesn't have


class MessageError(ErrorDetail):
    status: int  # the HTTP status it was first reported with


class ChatMessage(BaseModel):
    id: int
    question: str
    created_at: str
    # Exactly one of the two is set.
    result: QueryResponse | None
    error: MessageError | None


class ChatSummary(BaseModel):
    id: str
    title: str
    updated_at: str


class ChatList(BaseModel):
    chats: list[ChatSummary]


class ChatDetail(ChatSummary):
    messages: list[ChatMessage]
