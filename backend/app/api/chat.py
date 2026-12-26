import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.orchestrator import run_agent
from app.api.deps import get_current_user
from app.core.redis import get_redis
from app.core.security import create_access_token, verify_password
from app.db import get_session
from app.db.enums import ConversationStatus, MessageType, SenderType
from app.db.models import User
from app.observability.langfuse import create_business_trace_id
from app.observability.trace_context import trace_id_var
from app.schemas.auth import LoginRequest, LoginResponse
from app.schemas.chat import ConversationStatusOut, MessageOut, MessageRequest
from app.services import conversation_service
from app.ws.manager import manager

router = APIRouter(prefix="/api/chat", tags=["chat"])
logger = logging.getLogger(__name__)

_WAITING_REPLY = "人工客服接入后为您统一处理，请稍候。"


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/login", response_model=LoginResponse)
async def chat_login(body: LoginRequest, session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(User).where(User.account == body.account))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password):
        raise HTTPException(status_code=401, detail="账号或密码错误")
    token = create_access_token(subject=user.user_id, role="consumer")
    return LoginResponse(access_token=token)


@router.post("/message")
async def send_message(
    body: MessageRequest,
    user_id: str = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    conversation = await conversation_service.get_or_create_conversation(session, user_id)
    lock_name = f"conv:{conversation.conversation_id}:lock"
    redis = get_redis()

    async def gen():
        async with redis.lock(lock_name, timeout=30, blocking_timeout=5):
            now = datetime.now(timezone.utc)
            user_message = await conversation_service.save_message(
                session,
                conversation_id=conversation.conversation_id,
                sender_type=SenderType.USER,
                content=body.content,
                msg_type=MessageType.TEXT,
                sender_id=user_id,
                client_msg_id=body.client_msg_id,
            )
            conversation_service.touch_user_activity(conversation, now)

            trace_id = create_business_trace_id(user_message.message_id)
            trace_token = trace_id_var.set(trace_id)
            logger.info(
                "C2 message saved conversation_id=%s message_id=%s",
                conversation.conversation_id,
                user_message.message_id,
            )
            try:
                yield _sse(
                    "start",
                    {"message_id": user_message.message_id, "conversation_id": conversation.conversation_id},
                )

                reply_text: str = ""
                system_message_id: str | None = None

                if conversation.status == ConversationStatus.WAITING_HUMAN.value:
                    reply_text = _WAITING_REPLY
                    await conversation_service.save_message(
                        session,
                        conversation_id=conversation.conversation_id,
                        sender_type=SenderType.AGENT,
                        content=reply_text,
                        msg_type=MessageType.TEXT,
                    )
                    await session.commit()
                    logger.info("C2 completed status=%s", conversation.status)
                    yield _sse(
                        "done",
                        {
                            "reply_text": reply_text,
                            "conversation_status": conversation.status,
                            "system_message_id": None,
                        },
                    )
                    return

                if conversation.status == ConversationStatus.HUMAN_ACTIVE.value:
                    await session.commit()
                    logger.info("C2 completed status=%s", conversation.status)
                    yield _sse(
                        "done",
                        {
                            "reply_text": None,
                            "conversation_status": conversation.status,
                            "system_message_id": None,
                        },
                    )
                    return

                if conversation.status == ConversationStatus.ENDED.value:
                    conversation_service.revive_if_ended(conversation, now)

                async for event in run_agent(
                    session,
                    conversation,
                    user_id,
                    trace_id=trace_id,
                    case_id=body.case_id,
                ):
                    if event["type"] == "delta":
                        reply_text += event["content"]
                        yield _sse("delta", {"content": event["content"]})
                    elif event["type"] == "transfer":
                        system_message_id = event["data"].get("system_message_id")

                if system_message_id is not None:
                    reply_text = ""

                if system_message_id is None and reply_text:
                    await conversation_service.save_message(
                        session,
                        conversation_id=conversation.conversation_id,
                        sender_type=SenderType.AGENT,
                        content=reply_text,
                        msg_type=MessageType.TEXT,
                    )

                await session.commit()
                if system_message_id is not None:
                    await manager.broadcast_agents(
                        {"type": "pending_changed", "conversation_id": conversation.conversation_id, "status": conversation.status}
                    )
                    await manager.send_consumer(
                        user_id,
                        {
                            "type": "new_message",
                            "conversation_id": conversation.conversation_id,
                            "message": {
                                "message_id": system_message_id,
                                "sender_type": "system",
                                "sender_id": None,
                                "content": "正在为您转接人工，请稍候",
                                "msg_type": "system",
                            },
                        },
                    )
                logger.info("C2 completed status=%s", conversation.status)
                yield _sse(
                    "done",
                    {
                        "reply_text": reply_text or None,
                        "conversation_status": conversation.status,
                        "system_message_id": system_message_id,
                    },
                )
            finally:
                trace_id_var.reset(trace_token)

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.get("/history", response_model=list[MessageOut])
async def chat_history(
    user_id: str = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    conversation = await conversation_service.get_conversation(session, user_id)
    if conversation is None:
        return []
    messages = await conversation_service.list_messages(session, conversation.conversation_id)
    return [
        MessageOut(
            message_id=m.message_id,
            sender_type=m.sender_type,
            sender_id=m.sender_id,
            content=m.content,
            msg_type=m.msg_type,
            created_at=m.created_at,
        )
        for m in messages
    ]


@router.get("/status", response_model=ConversationStatusOut)
async def chat_status(
    user_id: str = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    conversation = await conversation_service.get_conversation(session, user_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return ConversationStatusOut(
        conversation_id=conversation.conversation_id,
        conversation_status=conversation.status,
        assigned_agent_id=conversation.assigned_agent_id,
    )


@router.post("/transfer")
async def chat_transfer(
    user_id: str = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    conversation = await conversation_service.get_or_create_conversation(session, user_id)
    now = datetime.now(timezone.utc)

    if conversation.status == ConversationStatus.WAITING_HUMAN.value:
        return {"conversation_status": conversation.status, "system_message_id": None}
    if conversation.status == ConversationStatus.HUMAN_ACTIVE.value:
        return {"conversation_status": conversation.status, "system_message_id": None}

    if conversation.status == ConversationStatus.ENDED.value:
        conversation_service.revive_if_ended(conversation, now)

    conversation.status = ConversationStatus.WAITING_HUMAN.value
    conversation.assigned_agent_id = None
    conversation.last_active_at = now

    system_message = await conversation_service.save_message(
        session,
        conversation_id=conversation.conversation_id,
        sender_type=SenderType.SYSTEM,
        content="正在为您转接人工，请稍候",
        msg_type=MessageType.SYSTEM,
    )
    await session.commit()
    await manager.broadcast_agents(
        {"type": "pending_changed", "conversation_id": conversation.conversation_id, "status": conversation.status}
    )
    await manager.send_consumer(
        user_id,
        {
            "type": "new_message",
            "conversation_id": conversation.conversation_id,
            "message": {
                "message_id": system_message.message_id,
                "sender_type": "system",
                "sender_id": None,
                "content": system_message.content,
                "msg_type": "system",
            },
        },
    )
    return {
        "conversation_status": conversation.status,
        "system_message_id": system_message.message_id,
    }