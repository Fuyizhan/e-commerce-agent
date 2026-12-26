import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from httpx import ASGITransport, AsyncClient

from app.db import async_session_factory, engine
from app.core.redis import reset_redis
from app.db.enums import ConversationStatus, MessageType, SenderType
from app.db.models import Ticket
from app.main import app

from app.services import conversation_service, ticket_service
from app.services.timeout_service import process_timeout_once


def run(coro):
    async def wrapper():
        try:
            return await coro
        finally:
            await engine.dispose()
            await reset_redis()
    return asyncio.run(wrapper())




async def _client():
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


async def _login(client, account):
    resp = await client.post("/api/chat/login", json={"account": account, "password": "123456"})
    assert resp.status_code == 200
    return resp.json()["access_token"]


async def _send(client, token, content):
    body = {"content": content, "client_msg_id": uuid.uuid4().hex}
    headers = {"Authorization": f"Bearer {token}"}
    events = []
    async with client.stream("POST", "/api/chat/message", json=body, headers=headers) as resp:
        assert resp.status_code == 200
        async for line in resp.aiter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    done = events[-1] if events else None
    return events, done


async def _set_status(user_id, status, *, last_active_at=None, assigned_agent_id=None, ended_at=None):
    async with async_session_factory() as session:
        conversation = await conversation_service.get_conversation(session, user_id)
        conversation.status = status
        conversation.assigned_agent_id = assigned_agent_id
        conversation.ended_at = ended_at
        conversation.last_active_at = last_active_at or datetime.now(timezone.utc)
        await session.commit()


async def fake_reply(session, conversation, user_id, **kwargs):
    yield {"type": "delta", "content": "测试回复"}
    yield {"type": "done_text", "text": "测试回复"}


async def fake_ticket(session, conversation, user_id, **kwargs):
    created = await ticket_service.create_or_reuse(
        session,
        user_id=user_id,
        conversation_id=conversation.conversation_id,
        ticket_type="催发货",
        description="测试建单",
        order_id="ORD1001",
    )
    text = f"已创建工单 {created['data']['ticket_id']}"
    yield {"type": "delta", "content": text}
    yield {"type": "done_text", "text": text}


async def fake_transfer(session, conversation, user_id, **kwargs):
    conversation.status = ConversationStatus.WAITING_HUMAN.value
    conversation.assigned_agent_id = None
    system_message = await conversation_service.save_message(
        session,
        conversation_id=conversation.conversation_id,
        sender_type=SenderType.SYSTEM,
        content="正在为您转接人工，请稍候",
        msg_type=MessageType.SYSTEM,
    )
    await session.flush()
    yield {"type": "transfer", "data": {"system_message_id": system_message.message_id, "status": "WAITING_HUMAN"}}


def test_ai_active_reply_persisted(monkeypatch):
    async def body():
        monkeypatch.setattr("app.api.chat.run_agent", fake_reply)
        async with await _client() as client:
            token = await _login(client, "zhangsan")
            events, done = await _send(client, token, "你好")
        assert done["reply_text"] == "测试回复"
        assert done["conversation_status"] == "AI_ACTIVE"
        assert any(e.get("content") == "测试回复" for e in events)
        async with async_session_factory() as session:
            conversation = await conversation_service.get_conversation(session, "U001")
            messages = await conversation_service.list_messages(session, conversation.conversation_id)
            assert any(m.sender_type == "user" for m in messages)
            assert any(m.sender_type == "agent" for m in messages)
    run(body())


def test_waiting_human_fixed_reply(monkeypatch):
    async def body():
        await _set_status("U002", ConversationStatus.WAITING_HUMAN.value)
        async def should_not_run(session, conversation, user_id):
            raise AssertionError("WAITING_HUMAN 不应调用 Agent")
            yield
        monkeypatch.setattr("app.api.chat.run_agent", should_not_run)
        async with await _client() as client:
            token = await _login(client, "lisi")
            _, done = await _send(client, token, "在吗")
        assert done["reply_text"] == "人工客服接入后为您统一处理，请稍候。"
        assert done["conversation_status"] == "WAITING_HUMAN"
    run(body())


def test_human_active_no_reply(monkeypatch):
    async def body():
        await _set_status("U003", ConversationStatus.HUMAN_ACTIVE.value, assigned_agent_id="A001")
        async def should_not_run(session, conversation, user_id):
            raise AssertionError("HUMAN_ACTIVE 不应调用 Agent")
            yield
        monkeypatch.setattr("app.api.chat.run_agent", should_not_run)
        async with await _client() as client:
            token = await _login(client, "wangwu")
            _, done = await _send(client, token, "人工在吗")
        assert done["reply_text"] is None
        assert done["conversation_status"] == "HUMAN_ACTIVE"
    run(body())


def test_ended_revives_to_ai(monkeypatch):
    async def body():
        await _set_status("U001", ConversationStatus.ENDED.value, ended_at=datetime.now(timezone.utc))
        monkeypatch.setattr("app.api.chat.run_agent", fake_reply)
        async with await _client() as client:
            token = await _login(client, "zhangsan")
            _, done = await _send(client, token, "我又来了")
        assert done["reply_text"] == "测试回复"
        assert done["conversation_status"] == "AI_ACTIVE"
        async with async_session_factory() as session:
            conversation = await conversation_service.get_conversation(session, "U001")
            assert conversation.ended_at is None
            assert conversation.assigned_agent_id is None
    run(body())


def test_transfer_flow(monkeypatch):
    async def body():
        await _set_status("U002", ConversationStatus.AI_ACTIVE.value)
        monkeypatch.setattr("app.api.chat.run_agent", fake_transfer)
        async with await _client() as client:
            token = await _login(client, "lisi")
            _, done = await _send(client, token, "我要投诉，转人工")
        assert done["reply_text"] is None
        assert done["conversation_status"] == "WAITING_HUMAN"
        assert done["system_message_id"] is not None
        async with async_session_factory() as session:
            conversation = await conversation_service.get_conversation(session, "U002")
            messages = await conversation_service.list_messages(session, conversation.conversation_id)
            assert any(m.sender_type == "system" for m in messages)
    run(body())


def test_create_ticket_flow(monkeypatch):
    async def body():
        await _set_status("U001", ConversationStatus.AI_ACTIVE.value)
        monkeypatch.setattr("app.api.chat.run_agent", fake_ticket)
        async with await _client() as client:
            token = await _login(client, "zhangsan")
            _, done = await _send(client, token, "帮我催发货")
        assert "已创建工单" in done["reply_text"]
        async with async_session_factory() as session:
            conversation = await conversation_service.get_conversation(session, "U001")
            tickets = await session.execute(
                select(Ticket).where(Ticket.conversation_id == conversation.conversation_id)
            )
            assert tickets.scalars().first() is not None
    run(body())


def test_timeout_ends_conversation():
    async def body():
        old = datetime.now(timezone.utc) - timedelta(minutes=11)
        await _set_status("U003", ConversationStatus.AI_ACTIVE.value, last_active_at=old, assigned_agent_id="A001")
        async with async_session_factory() as session:
            await process_timeout_once(session)
        async with async_session_factory() as session:
            conversation = await conversation_service.get_conversation(session, "U003")
            assert conversation.status == "ENDED"
            assert conversation.assigned_agent_id is None
            assert conversation.ended_at is not None
    run(body())