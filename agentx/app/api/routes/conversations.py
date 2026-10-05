"""REST endpoints for Postgres-backed chat history."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.schemas import ConversationCreate, ConversationRead, MessageRead
from app.core.security import verify_auth
from app.services.history_service import HistoryService

router = APIRouter(
    prefix="/conversations",
    tags=["conversations"],
    dependencies=[Depends(verify_auth)],
)


def _history(request: Request) -> HistoryService:
    return request.app.state.history_service


@router.post(
    "",
    response_model=ConversationRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    payload: ConversationCreate, request: Request
) -> ConversationRead:
    return await _history(request).create_conversation(
        title=payload.title, matter_id=payload.matter_id
    )


@router.get("", response_model=list[ConversationRead])
async def list_conversations(
    request: Request,
    limit: int = Query(20, ge=1, le=100),
) -> list[ConversationRead]:
    return await _history(request).list_conversations(limit=limit)


@router.get("/{conversation_id}/messages", response_model=list[MessageRead])
async def get_conversation_messages(
    conversation_id: str, request: Request
) -> list[MessageRead]:
    return await _history(request).get_messages(conversation_id)
