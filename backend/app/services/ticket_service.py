import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import TICKET_TYPES, TicketStatus
from app.db.models import Order, Ticket


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _new_ticket_id() -> str:
    return f"TK{uuid.uuid4().hex[:10].upper()}"


async def create_or_reuse(
    session: AsyncSession,
    *,
    user_id: str,
    conversation_id: str,
    ticket_type: str,
    description: str,
    order_id: str | None = None,
) -> dict:
    if ticket_type not in TICKET_TYPES and ticket_type != "转人工":
        return {"success": False, "reason": "INVALID_TYPE", "message": "工单类型非法"}

    if order_id is not None:
        result = await session.execute(
            select(Order).where(Order.order_id == order_id, Order.user_id == user_id)
        )
        order = result.scalar_one_or_none()
        if order is None:
            return {"success": False, "reason": "NOT_FOUND", "message": "未查询到该订单"}

    result = await session.execute(
        select(Ticket).where(
            Ticket.user_id == user_id,
            Ticket.type == ticket_type,
            Ticket.status != TicketStatus.COMPLETED.value,
        )
    )
    existing = result.scalars().first()
    if existing is not None:
        return {
            "success": True,
            "data": {
                "ticket_id": existing.ticket_id,
                "reused": True,
                "message": f"已复用工单 {existing.ticket_id}",
            },
        }

    ticket = Ticket(
        ticket_id=_new_ticket_id(),
        user_id=user_id,
        conversation_id=conversation_id,
        order_id=order_id,
        type=ticket_type,
        description=description,
        status=TicketStatus.PENDING.value,
        source="agent",
        created_at=_now(),
        updated_at=_now(),
    )
    session.add(ticket)
    await session.flush()
    return {
        "success": True,
        "data": {
            "ticket_id": ticket.ticket_id,
            "reused": False,
            "message": f"已创建工单 {ticket.ticket_id}",
        },
    }