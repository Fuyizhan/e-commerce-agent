import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import ConversationStatus, MessageType, SenderType
from app.db.models import Conversation, Message


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def get_conversation(session: AsyncSession, user_id: str) -> Conversation | None:
    result = await session.execute(
        select(Conversation).where(Conversation.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def get_or_create_conversation(session: AsyncSession, user_id: str) -> Conversation:
    conv = await get_conversation(session, user_id)
    if conv is None:
        conv = Conversation(
            conversation_id=f"C-{user_id}",
            user_id=user_id,
            status=ConversationStatus.AI_ACTIVE.value,
            created_at=_now(),
        )
        session.add(conv)
        await session.flush()
    return conv


async def save_message(
    session: AsyncSession,
    *,
    conversation_id: str,
    sender_type: SenderType,
    content: str,
    msg_type: MessageType = MessageType.TEXT,
    sender_id: str | None = None,
    client_msg_id: str | None = None,
) -> Message:
    message = Message(
        message_id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        sender_type=sender_type,
        sender_id=sender_id,
        content=content,
        msg_type=msg_type,
        client_msg_id=client_msg_id,
        created_at=_now(),
    )
    session.add(message)
    await session.flush()
    return message


async def find_user_message(
    session: AsyncSession, conversation_id: str, client_msg_id: str
) -> Message | None:
    result = await session.execute(
        select(Message).where(
            Message.conversation_id == conversation_id,
            Message.client_msg_id == client_msg_id,
        )
    )
    return result.scalar_one_or_none()


async def find_reply_after(
    session: AsyncSession, conversation_id: str, after: datetime
) -> Message | None:
    result = await session.execute(
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.created_at > after,
        )
        .order_by(Message.created_at.asc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def list_messages(session: AsyncSession, conversation_id: str) -> list[Message]:
    result = await session.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc(), Message.message_id.asc())
    )
    return list(result.scalars().all())


def touch_user_activity(conversation: Conversation, at: datetime) -> None:
    conversation.last_user_message_at = at
    conversation.last_active_at = at


def revive_if_ended(conversation: Conversation, at: datetime) -> bool:
    if conversation.status == ConversationStatus.ENDED.value:
        conversation.status = ConversationStatus.AI_ACTIVE.value
        conversation.ended_at = None
        conversation.assigned_agent_id = None
        conversation.last_active_at = at
        return True
    return False