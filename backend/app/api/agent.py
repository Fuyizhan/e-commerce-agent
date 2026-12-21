from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_agent
from app.core.security import create_access_token, verify_password
from app.db import get_session
from app.db.enums import ConversationStatus, MessageType, SenderType, TicketStatus
from app.db.models import Agent, Conversation, Message, Ticket, User
from app.rag import service as rag_service
from app.schemas.agent import AgentMessageRequest, TicketStatusRequest
from app.schemas.auth import LoginRequest, LoginResponse
from app.schemas.knowledge import KnowledgeCreate
from app.services import conversation_service, takeover_service
from app.ws.manager import manager

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/login", response_model=LoginResponse)
async def agent_login(body: LoginRequest, session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Agent).where(Agent.account == body.account))
    agent = result.scalar_one_or_none()
    if agent is None or not verify_password(body.password, agent.password):
        raise HTTPException(status_code=401, detail="账号或密码错误")
    token = create_access_token(subject=agent.agent_id, role="agent")
    return LoginResponse(access_token=token)


@router.get("/conversations")
async def list_conversations(
    status: str | None = None,
    _: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    stmt = (
        select(Conversation, User.nickname)
        .join(User, Conversation.user_id == User.user_id)
        .order_by(Conversation.last_active_at.desc())
    )
    if status:
        stmt = stmt.where(Conversation.status == status)
    result = await session.execute(stmt)
    return [
        {
            "conversation_id": conv.conversation_id,
            "user_id": conv.user_id,
            "nickname": nickname,
            "status": conv.status,
            "assigned_agent_id": conv.assigned_agent_id,
            "last_active_at": conv.last_active_at.isoformat() if conv.last_active_at else None,
        }
        for conv, nickname in result.all()
    ]


@router.get("/conversation/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    _: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    conversation = await session.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    user = await session.get(User, conversation.user_id)
    messages = await conversation_service.list_messages(session, conversation_id)
    return {
        "conversation": {
            "conversation_id": conversation.conversation_id,
            "user_id": conversation.user_id,
            "nickname": user.nickname if user else "",
            "status": conversation.status,
            "assigned_agent_id": conversation.assigned_agent_id,
            "last_active_at": conversation.last_active_at.isoformat() if conversation.last_active_at else None,
        },
        "messages": [
            {
                "message_id": m.message_id,
                "sender_type": m.sender_type,
                "sender_id": m.sender_id,
                "content": m.content,
                "msg_type": m.msg_type,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in messages
        ],
    }


async def _do_takeover(conversation_id: str, agent_id: str, session: AsyncSession) -> dict:
    ok, result = await takeover_service.takeover(session, conversation_id, agent_id)
    if not ok:
        raise HTTPException(status_code=409 if result != "会话不存在" else 404, detail=result)

    conversation = result
    agent = await session.get(Agent, agent_id)
    system_message = await conversation_service.save_message(
        session,
        conversation_id=conversation.conversation_id,
        sender_type=SenderType.SYSTEM,
        content=f"人工客服 {agent.name if agent else agent_id} 已接入",
        msg_type=MessageType.SYSTEM,
    )
    handover = await takeover_service.build_handover(session, conversation)
    await session.commit()

    system_payload = {
        "message_id": system_message.message_id,
        "sender_type": "system",
        "sender_id": None,
        "content": system_message.content,
        "msg_type": "system",
        "created_at": system_message.created_at.isoformat() if system_message.created_at else None,
    }
    await manager.send_consumer(
        conversation.user_id,
        {"type": "new_message", "conversation_id": conversation.conversation_id, "message": system_payload},
    )
    await manager.broadcast_agents(
        {
            "type": "takeover_success",
            "conversation_id": conversation.conversation_id,
            "assigned_agent_id": agent_id,
            "assigned_agent_name": agent.name if agent else agent_id,
            "status": conversation.status,
        }
    )
    await manager.broadcast_agents(
        {
            "type": "pending_changed",
            "conversation_id": conversation.conversation_id,
            "status": conversation.status,
        }
    )
    handover["system_message_id"] = system_message.message_id
    return handover


@router.post("/conversation/{conversation_id}/takeover")
async def takeover_conversation(
    conversation_id: str,
    agent_id: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    return await _do_takeover(conversation_id, agent_id, session)


@router.post("/pending/{conversation_id}/takeover")
async def takeover_pending(
    conversation_id: str,
    agent_id: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    return await _do_takeover(conversation_id, agent_id, session)


@router.post("/conversation/{conversation_id}/message")
async def send_human_message(
    conversation_id: str,
    body: AgentMessageRequest,
    agent_id: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    conversation = await session.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    if conversation.status != ConversationStatus.HUMAN_ACTIVE.value:
        raise HTTPException(status_code=409, detail="会话不在人工接待中")
    if conversation.assigned_agent_id != agent_id:
        raise HTTPException(status_code=403, detail="当前客服不是该会话接管人")

    message = await conversation_service.save_message(
        session,
        conversation_id=conversation_id,
        sender_type=SenderType.HUMAN,
        content=body.content,
        msg_type=MessageType.TEXT,
        sender_id=agent_id,
    )
    await session.commit()

    payload = {
        "message_id": message.message_id,
        "sender_type": "human",
        "sender_id": agent_id,
        "content": message.content,
        "msg_type": "text",
        "created_at": message.created_at.isoformat() if message.created_at else None,
    }
    await manager.send_consumer(
        conversation.user_id,
        {"type": "new_message", "conversation_id": conversation_id, "message": payload},
    )
    await manager.broadcast_agents(
        {"type": "new_message", "conversation_id": conversation_id, "message": payload}
    )
    return payload


@router.get("/pending")
async def pending_list(
    _: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(
        select(Conversation, User.nickname)
        .join(User, Conversation.user_id == User.user_id)
        .where(Conversation.status == ConversationStatus.WAITING_HUMAN.value)
        .order_by(Conversation.last_active_at.asc())
    )
    items = []
    for conv, nickname in result.all():
        count = await session.scalar(
            select(func.count(Ticket.ticket_id)).where(
                Ticket.user_id == conv.user_id,
                Ticket.status != TicketStatus.COMPLETED.value,
            )
        )
        items.append(
            {
                "conversation_id": conv.conversation_id,
                "user_id": conv.user_id,
                "nickname": nickname,
                "wait_started_at": conv.last_active_at.isoformat() if conv.last_active_at else None,
                "ticket_count": count or 0,
            }
        )
    return items


@router.get("/tickets")
async def list_tickets(
    _: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(
        select(Ticket, User.nickname)
        .join(User, Ticket.user_id == User.user_id)
        .where(Ticket.status != TicketStatus.COMPLETED.value)
        .order_by(Ticket.created_at.asc())
    )
    return [
        {
            "ticket_id": t.ticket_id,
            "user_id": t.user_id,
            "nickname": nickname,
            "conversation_id": t.conversation_id,
            "order_id": t.order_id,
            "type": t.type,
            "description": t.description,
            "status": t.status,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t, nickname in result.all()
    ]


@router.get("/tickets/{ticket_id}")
async def get_ticket(
    ticket_id: str,
    _: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    ticket = await session.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="工单不存在")
    return {
        "ticket_id": ticket.ticket_id,
        "user_id": ticket.user_id,
        "conversation_id": ticket.conversation_id,
        "order_id": ticket.order_id,
        "type": ticket.type,
        "description": ticket.description,
        "status": ticket.status,
        "source": ticket.source,
        "assigned_agent_id": ticket.assigned_agent_id,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
    }


@router.patch("/tickets/{ticket_id}/status")
async def update_ticket_status(
    ticket_id: str,
    body: TicketStatusRequest,
    agent_id: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    if body.status not in (TicketStatus.PROCESSING.value, TicketStatus.COMPLETED.value):
        raise HTTPException(status_code=400, detail="非法工单状态")
    ticket = await session.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="工单不存在")
    if ticket.status == body.status:
        return {"ticket_id": ticket_id, "status": ticket.status}
    if body.status == TicketStatus.PROCESSING.value and ticket.status != TicketStatus.PENDING.value:
        raise HTTPException(status_code=409, detail="只能从待处理变更为处理中")
    if body.status == TicketStatus.COMPLETED.value and ticket.status != TicketStatus.PROCESSING.value:
        raise HTTPException(status_code=409, detail="只能从处理中变更为已完成")
    ticket.status = body.status
    ticket.updated_at = datetime.now(timezone.utc)
    await session.commit()
    return {"ticket_id": ticket_id, "status": ticket.status}


@router.get("/user/{user_id}/tickets")
async def user_tickets(
    user_id: str,
    _: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    tickets = await takeover_service.list_unfinished_tickets(session, user_id)
    return [
        {
            "ticket_id": t.ticket_id,
            "conversation_id": t.conversation_id,
            "order_id": t.order_id,
            "type": t.type,
            "description": t.description,
            "status": t.status,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t in tickets
    ]


@router.get("/knowledge")
def list_knowledge(limit: int = 100, offset: int = 0):
    return rag_service.list_chunks(limit=limit, offset=offset)


@router.post("/knowledge")
def create_knowledge(body: KnowledgeCreate):
    rag_service.create_chunk(
        chunk_id=body.chunk_id,
        content=body.content,
        category=body.category,
        related_sku=body.related_sku,
        source=body.source,
    )
    return {"chunk_id": body.chunk_id}


@router.put("/knowledge/{chunk_id}")
def update_knowledge(chunk_id: str, body: KnowledgeCreate):
    rag_service.delete_chunk(chunk_id)
    rag_service.create_chunk(
        chunk_id=chunk_id,
        content=body.content,
        category=body.category,
        related_sku=body.related_sku,
        source=body.source,
    )
    return {"chunk_id": chunk_id}


@router.delete("/knowledge/{chunk_id}")
def delete_knowledge(chunk_id: str):
    rag_service.delete_chunk(chunk_id)
    return {"chunk_id": chunk_id}