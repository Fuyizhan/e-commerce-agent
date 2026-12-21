from datetime import datetime, timezone

from sqlalchemy import case, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import ConversationStatus, TicketStatus
from app.db.models import Agent, Conversation, Ticket


async def takeover(session: AsyncSession, conversation_id: str, agent_id: str) -> tuple[bool, Conversation | str]:
    now = datetime.now(timezone.utc)
    stmt = (
        update(Conversation)
        .where(
            Conversation.conversation_id == conversation_id,
            Conversation.status.in_(
                [
                    ConversationStatus.AI_ACTIVE.value,
                    ConversationStatus.WAITING_HUMAN.value,
                    ConversationStatus.ENDED.value,
                ]
            ),
        )
        .values(
            status=ConversationStatus.HUMAN_ACTIVE.value,
            assigned_agent_id=agent_id,
            ended_at=None,
            last_active_at=case(
                (Conversation.status == ConversationStatus.ENDED.value, now),
                else_=Conversation.last_active_at,
            ),
        )
        .returning(Conversation.conversation_id)
    )
    result = await session.execute(stmt)
    if result.first() is None:
        conversation = await session.get(Conversation, conversation_id)
        if conversation is None:
            return False, "会话不存在"
        if conversation.assigned_agent_id:
            agent = await session.get(Agent, conversation.assigned_agent_id)
            name = agent.name if agent else conversation.assigned_agent_id
            return False, f"已被 {name} 接管"
        return False, "当前状态不可接管"

    await session.flush()
    conversation = await session.get(Conversation, conversation_id)
    return True, conversation


async def list_unfinished_tickets(session: AsyncSession, user_id: str) -> list[Ticket]:
    result = await session.execute(
        select(Ticket)
        .where(Ticket.user_id == user_id, Ticket.status != TicketStatus.COMPLETED.value)
        .order_by(Ticket.created_at.asc())
    )
    return list(result.scalars().all())


async def build_handover(session: AsyncSession, conversation: Conversation) -> dict:
    tickets = await list_unfinished_tickets(session, conversation.user_id)
    return {
        "conversation_id": conversation.conversation_id,
        "user_id": conversation.user_id,
        "status": conversation.status,
        "assigned_agent_id": conversation.assigned_agent_id,
        "wait_started_at": conversation.last_active_at.isoformat() if conversation.last_active_at else None,
        "tickets": [
            {
                "ticket_id": t.ticket_id,
                "type": t.type,
                "status": t.status,
                "order_id": t.order_id,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in tickets
        ],
    }