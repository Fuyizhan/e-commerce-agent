from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import ConversationStatus, TRANSFER_REASONS, MessageType, SenderType, TicketStatus
from app.db.models import Conversation, Message, Ticket
from app.services import ticket_service


def _now() -> datetime:
    return datetime.now(timezone.utc)


_REASON_ALIASES = {
    "投诉": "complaint",
    "转人工": "explicit_user_request",
    "加急": "expedite_confirmed",
    "情绪激动": "strong_emotion",
    "用户要求转人工": "explicit_user_request",
}


async def transfer_to_human(
    session: AsyncSession,
    *,
    user_id: str,
    conversation: Conversation,
    reason: str,
) -> dict:
    reason = _REASON_ALIASES.get(reason, reason)
    if reason not in TRANSFER_REASONS:
        return {"success": False, "reason": "INVALID_REASON", "message": "转人工原因非法"}

    if conversation.status in (
        ConversationStatus.WAITING_HUMAN.value,
        ConversationStatus.HUMAN_ACTIVE.value,
    ):
        return {
            "success": True,
            "data": {
                "ticket_id": None,
                "reused": True,
                "status": conversation.status,
                "system_message_id": None,
                "message": "已在人工流程中",
            },
        }

    result = await session.execute(
        select(Ticket).where(
            Ticket.user_id == user_id,
            Ticket.status != TicketStatus.COMPLETED.value,
        )
    )
    existing = result.scalars().first()

    if existing is not None:
        ticket_id = existing.ticket_id
        reused = True
    else:
        created = await ticket_service.create_or_reuse(
            session,
            user_id=user_id,
            conversation_id=conversation.conversation_id,
            ticket_type="转人工",
            description="用户主动请求转人工",
            order_id=None,
        )
        if not created["success"]:
            return created
        ticket_id = created["data"]["ticket_id"]
        reused = False

    conversation.status = ConversationStatus.WAITING_HUMAN.value
    conversation.assigned_agent_id = None
    conversation.last_active_at = _now()

    system_message = Message(
        message_id=f"sys-{_now().timestamp():.0f}",
        conversation_id=conversation.conversation_id,
        sender_type=SenderType.SYSTEM.value,
        sender_id=None,
        content="正在为您转接人工，请稍候",
        msg_type=MessageType.SYSTEM.value,
        client_msg_id=None,
        created_at=_now(),
    )
    session.add(system_message)
    await session.flush()

    return {
        "success": True,
        "data": {
            "ticket_id": ticket_id,
            "reused": reused,
            "status": ConversationStatus.WAITING_HUMAN.value,
            "system_message_id": system_message.message_id,
            "message": "已转人工",
        },
    }