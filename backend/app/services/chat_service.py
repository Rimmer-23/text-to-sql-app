"""Chats: every question and its answer, kept so a conversation can be reopened later.

They live in their own SQLite file next to the workspace's data. AI-written SQL runs on a
connection to the data file only, with ATTACH disabled, so it can never reach the chats.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.ai.base import AIProvider
from app.ai.prompts import PastQuestion
from app.databases.base import Database, QueryResult, SchemaTable
from app.errors import AppError, ErrorCode
from app.services import question_service

CHATS_DB_FILENAME = "chats.db"

# How many earlier questions the AI sees. Follow-ups refer to the last few; more only costs tokens.
MAX_HISTORY = 5
_MAX_TITLE_CHARS = 100

_SCHEMA = """
CREATE TABLE IF NOT EXISTS chats (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    result TEXT,  -- JSON; exactly one of result and error is set
    error TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_by_chat ON messages(chat_id, id);
"""


@dataclass
class Chat:
    id: str
    title: str
    updated_at: str


@dataclass
class Message:
    id: int
    question: str
    created_at: str
    result: dict[str, Any] | None
    error: dict[str, Any] | None


def list_chats(db_path: Path) -> list[Chat]:
    """Most recent first. A chat whose first question is still being answered isn't listed."""
    with _connect(db_path) as conn:
        rows = conn.execute("""
            SELECT id, title, updated_at FROM chats
            WHERE EXISTS (SELECT 1 FROM messages WHERE chat_id = chats.id)
            ORDER BY updated_at DESC, rowid DESC
            """)
        return [Chat(*row) for row in rows]


def get_chat(db_path: Path, chat_id: str) -> tuple[Chat, list[Message]]:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT id, title, updated_at FROM chats WHERE id = ?", (chat_id,)
        ).fetchone()
        if row is None:
            raise _chat_not_found(chat_id)
        messages = conn.execute(
            "SELECT id, question, created_at, result, error FROM messages "
            "WHERE chat_id = ? ORDER BY id",
            (chat_id,),
        )
        return Chat(*row), [
            Message(id_, question, created_at, _from_json(result), _from_json(error))
            for id_, question, created_at, result, error in messages
        ]


def delete_chat(db_path: Path, chat_id: str) -> None:
    with _connect(db_path) as conn:
        if conn.execute("DELETE FROM chats WHERE id = ?", (chat_id,)).rowcount == 0:
            raise _chat_not_found(chat_id)


def ask(
    ai: AIProvider,
    db_path: Path,
    database: Database,
    schema: list[SchemaTable],
    chat_id: str,
    question: str,
    *,
    max_rows: int,
    timeout_seconds: float,
) -> Message:
    """Answer a question within a chat and remember both. The first question starts the chat.

    `db_path` locates the chats, `database` holds the tables the question is about.
    """
    history = _open_chat(db_path, chat_id, question)
    try:
        result = question_service.answer_question(
            ai,
            database,
            schema,
            question,
            history=history,
            max_rows=max_rows,
            timeout_seconds=timeout_seconds,
        )
    except AppError as exc:
        error = {
            "code": exc.code,
            "message": exc.message,
            "status": exc.status_code,
            "sql": exc.sql,
        }
        _add_message(db_path, chat_id, question, error=error)
        raise
    return _add_message(db_path, chat_id, question, result=result)


def _open_chat(db_path: Path, chat_id: str, question: str) -> list[PastQuestion]:
    title = " ".join(question.split())[:_MAX_TITLE_CHARS]
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO chats (id, title, updated_at) VALUES (?, ?, ?)",
            (chat_id, title, _now()),
        )
        rows = conn.execute(
            "SELECT question, COALESCE(json_extract(result, '$.ai_sql'), "
            "json_extract(result, '$.sql')) FROM messages "
            "WHERE chat_id = ? AND result IS NOT NULL ORDER BY id DESC LIMIT ?",
            (chat_id, MAX_HISTORY),
        ).fetchall()
    return [PastQuestion(question=past, sql=sql) for past, sql in reversed(rows)]


def _add_message(
    db_path: Path,
    chat_id: str,
    question: str,
    *,
    result: QueryResult | None = None,
    error: dict[str, Any] | None = None,
) -> Message:
    now = _now()
    result_json = _to_json(asdict(result)) if result else None
    error_json = _to_json(error) if error else None
    with _connect(db_path) as conn:
        updated = conn.execute("UPDATE chats SET updated_at = ? WHERE id = ?", (now, chat_id))
        if updated.rowcount == 0:  # deleted while the AI was answering: don't bring it back
            raise _chat_not_found(chat_id)
        message_id = conn.execute(
            "INSERT INTO messages (chat_id, question, result, error, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (chat_id, question, result_json, error_json, now),
        ).lastrowid
    assert message_id is not None
    return Message(message_id, question, now, _from_json(result_json), _from_json(error_json))


@contextmanager
def _connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Opens the chats next to `db_path`, creating them on first use. Commits on success."""
    conn = sqlite3.connect(db_path.with_name(CHATS_DB_FILENAME))
    try:
        conn.executescript(_SCHEMA)
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            yield conn
    finally:
        conn.close()


def _to_json(value: dict[str, Any]) -> str:
    # The only SQLite value JSON doesn't know is a blob.
    return json.dumps(value, ensure_ascii=False, default=lambda blob: blob.decode(errors="replace"))


def _from_json(text: str | None) -> dict[str, Any] | None:
    return json.loads(text) if text is not None else None


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _chat_not_found(chat_id: str) -> AppError:
    return AppError(ErrorCode.CHAT_NOT_FOUND, f"Chat '{chat_id}' not found", 404)
