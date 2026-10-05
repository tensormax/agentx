"""PostgreSQL-backed persistence for chat conversations and messages.

The service is deliberately optional: when ``DATABASE_URL`` is empty it is
disabled and existing task endpoints continue to work exactly as before.
"""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.api.schemas import ConversationRead, MessageRead
from app.core.exceptions import ConversationNotFoundError, HistoryUnavailable
from app.core.logging import get_logger
from app.db.models import Base, Conversation, Message

logger = get_logger("services.history")

DEFAULT_TITLE = "New conversation"


def generate_conversation_title(text: str, max_length: int = 70) -> str:
    """Create a concise, deterministic title from the first user prompt."""

    normalized = " ".join((text or "").split())
    if not normalized:
        return DEFAULT_TITLE
    first_sentence = re.split(r"(?<=[.!?])\s+", normalized, maxsplit=1)[0]
    if len(first_sentence) > max_length:
        shortened = first_sentence[:max_length].rsplit(" ", 1)[0]
        return f"{shortened}…" if shortened else f"{first_sentence[:max_length]}…"
    return first_sentence[:1].upper() + first_sentence[1:]


def _normalize_dsn(dsn: str) -> str:
    """Point plain Postgres URLs at the installed psycopg async driver."""

    if dsn.startswith("postgresql+") or dsn.startswith("sqlite+"):
        return dsn
    if dsn.startswith("postgres://"):
        return "postgresql+psycopg://" + dsn[len("postgres://") :]
    if dsn.startswith("postgresql://"):
        return "postgresql+psycopg://" + dsn[len("postgresql://") :]
    return dsn


class HistoryService:
    """Async SQLAlchemy service used by routes and the task runner."""

    def __init__(self, dsn: str | None = None, engine: AsyncEngine | None = None) -> None:
        self.enabled = bool(dsn or engine)
        self._engine: AsyncEngine | None = engine
        if self._engine is None and dsn:
            self._engine = create_async_engine(
                _normalize_dsn(dsn),
                pool_pre_ping=True,
                pool_size=5,
                max_overflow=5,
                connect_args={"connect_timeout": 5},
            )
        self._sessions: async_sessionmaker[AsyncSession] | None = (
            async_sessionmaker(self._engine, expire_on_commit=False) if self._engine else None
        )

    async def initialize(self) -> bool:
        """Create tables when history is enabled; never fail or hang app startup."""

        if not self.enabled or self._engine is None:
            return False
        try:
            async with asyncio.timeout(8):
                async with self._engine.begin() as connection:
                    await connection.run_sync(Base.metadata.create_all)
            logger.info("chat history tables ready")
            return True
        except (SQLAlchemyError, TimeoutError, OSError) as exc:
            self.enabled = False
            try:
                await self._engine.dispose()
            except Exception:
                pass
            self._sessions = None
            logger.warning("chat history disabled; could not initialise Postgres: %s", exc)
            return False

    async def close(self) -> None:
        if self._engine is not None:
            await self._engine.dispose()

    def status(self) -> str:
        return "enabled" if self.enabled else "disabled"

    async def ping(self) -> bool:
        if not self.enabled or self._engine is None:
            return False
        try:
            async with self._engine.connect() as connection:
                await connection.exec_driver_sql("SELECT 1")
            return True
        except SQLAlchemyError:
            return False

    def _session(self) -> async_sessionmaker[AsyncSession]:
        if not self.enabled or self._sessions is None:
            raise HistoryUnavailable(
                "Chat history is not configured. Set DATABASE_URL to enable Postgres."
            )
        return self._sessions

    async def create_conversation(
        self, title: str | None = None, matter_id: str | None = None
    ) -> ConversationRead:
        async with self._session()() as session:
            conversation = Conversation(
                title=(title or DEFAULT_TITLE).strip() or DEFAULT_TITLE,
                matter_id=matter_id,
            )
            session.add(conversation)
            await session.commit()
            await session.refresh(conversation)
            return ConversationRead.model_validate(conversation)

    async def list_conversations(self, limit: int = 20) -> list[ConversationRead]:
        async with self._session()() as session:
            result = await session.execute(
                select(Conversation).order_by(Conversation.updated_at.desc()).limit(limit)
            )
            return [ConversationRead.model_validate(row) for row in result.scalars().all()]

    async def get_messages(self, conversation_id: str) -> list[MessageRead]:
        async with self._session()() as session:
            exists = await session.get(Conversation, conversation_id)
            if exists is None:
                raise ConversationNotFoundError(
                    f"Unknown conversation_id {conversation_id!r}"
                )
            result = await session.execute(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at.asc())
            )
            return [MessageRead.model_validate(row) for row in result.scalars().all()]

    async def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        attachments: dict[str, Any] | None = None,
        agent_trace: dict[str, Any] | None = None,
        title_hint: str | None = None,
    ) -> MessageRead:
        """Append a message and touch the conversation's ``updated_at``."""

        async with self._session()() as session:
            conversation = await session.get(Conversation, conversation_id)
            if conversation is None:
                raise ConversationNotFoundError(
                    f"Unknown conversation_id {conversation_id!r}"
                )
            if role == "user" and title_hint:
                candidate = generate_conversation_title(title_hint)
                if conversation.title == DEFAULT_TITLE and candidate != DEFAULT_TITLE:
                    conversation.title = candidate
            message = Message(
                conversation_id=conversation_id,
                role=role,
                content=content,
                attachments=attachments or {},
                agent_trace=agent_trace or {},
            )
            session.add(message)
            conversation.updated_at = datetime.now(timezone.utc)
            await session.commit()
            await session.refresh(message)
            return MessageRead.model_validate(message)

    async def record_prompt(
        self,
        conversation_id: str,
        prompt: str,
        attachments: dict[str, Any] | None = None,
    ) -> MessageRead:
        return await self.add_message(
            conversation_id,
            role="user",
            content=prompt,
            attachments=attachments,
            title_hint=prompt,
        )

    async def record_response(
        self,
        conversation_id: str,
        final_answer: str,
        agent_trace: dict[str, Any] | None = None,
    ) -> MessageRead:
        return await self.add_message(
            conversation_id,
            role="assistant",
            content=final_answer,
            agent_trace=agent_trace,
        )
