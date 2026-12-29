from dataclasses import asdict
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.ai.base import AIProvider
from app.ai.factory import get_ai_provider
from app.config import Settings, get_settings
from app.databases.sqlite import SQLiteDatabase
from app.models.schemas import ChatDetail, ChatList, ChatMessage, ChatSummary, QueryRequest
from app.services import chat_service, schema_service, workspace_service

router = APIRouter(prefix="/workspaces/{workspace_id}/chats", tags=["chats"])


@router.get("", response_model=ChatList)
def list_chats(workspace_id: str, settings: Settings = Depends(get_settings)) -> ChatList:
    db_path = workspace_service.get_db_path(settings.data_dir, workspace_id)
    chats = chat_service.list_chats(db_path)
    return ChatList(chats=[ChatSummary.model_validate(asdict(chat)) for chat in chats])


@router.get("/{chat_id}", response_model=ChatDetail)
def get_chat(
    workspace_id: str, chat_id: UUID, settings: Settings = Depends(get_settings)
) -> ChatDetail:
    db_path = workspace_service.get_db_path(settings.data_dir, workspace_id)
    chat, messages = chat_service.get_chat(db_path, str(chat_id))
    return ChatDetail(
        **asdict(chat),
        messages=[ChatMessage.model_validate(asdict(message)) for message in messages],
    )


@router.post("/{chat_id}/messages", response_model=ChatMessage)
def ask_in_chat(
    workspace_id: str,
    chat_id: UUID,
    request: QueryRequest,
    settings: Settings = Depends(get_settings),
    ai: AIProvider = Depends(get_ai_provider),
) -> ChatMessage:
    """The client picks the chat's id; its first message creates the chat."""
    db_path = workspace_service.get_db_path(settings.data_dir, workspace_id)
    database = SQLiteDatabase(db_path)
    message = chat_service.ask(
        ai,
        db_path,
        database,
        schema_service.get_schema_to_query(database),
        str(chat_id),
        request.question,
        max_rows=settings.max_result_rows,
        timeout_seconds=settings.query_timeout_seconds,
    )
    return ChatMessage.model_validate(asdict(message))


@router.delete("/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat(
    workspace_id: str, chat_id: UUID, settings: Settings = Depends(get_settings)
) -> None:
    db_path = workspace_service.get_db_path(settings.data_dir, workspace_id)
    chat_service.delete_chat(db_path, str(chat_id))
