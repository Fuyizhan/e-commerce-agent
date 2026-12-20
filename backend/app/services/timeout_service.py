import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db import async_session_factory
from app.db.enums import ConversationStatus
from app.db.models import Conversation

SCAN_INTERVAL_SECONDS = 10
SILENCE_TIMEOUT = timedelta(minutes=10)


async def process_timeout_once(session) -> int:
    cutoff = datetime.now(timezone.utc) - SILENCE_TIMEOUT
    result = await session.execute(
        select(Conversation).where(
            Conversation.status != ConversationStatus.ENDED.value,
            Conversation.last_active_at.is_not(None),
            Conversation.last_active_at <= cutoff,
        )
    )
    conversations = list(result.scalars().all())
    for conversation in conversations:
        conversation.status = ConversationStatus.ENDED
        conversation.ended_at = datetime.now(timezone.utc)
        conversation.assigned_agent_id = None
    if conversations:
        await session.commit()
    return len(conversations)


async def run_timeout_loop() -> None:
    while True:
        await asyncio.sleep(SCAN_INTERVAL_SECONDS)
        async with async_session_factory() as session:
            await process_timeout_once(session)