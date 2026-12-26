import asyncio

import pytest
from pydantic import ValidationError
from sqlalchemy import delete

from app.agent.tools import build_tools
from app.db import async_session_factory, engine
from app.db.enums import ConversationStatus
from app.db.models import Ticket

from app.services import conversation_service


def run(coro):
    async def wrapper():
        try:
            return await coro
        finally:
            await engine.dispose()
    return asyncio.run(wrapper())




async def _tools(user_id):
    async with async_session_factory() as session:
        conversation = await conversation_service.get_conversation(session, user_id)
        tools = {t.name: t for t in build_tools(session, user_id, conversation)}
        return session, conversation, tools


def test_tool_list_contains_all_8():
    async def body():
        _, _, tools = await _tools("U001")
        assert set(tools) == {
            "rag_search", "query_order", "query_logistics", "query_product",
            "query_after_sale", "list_user_orders", "create_ticket", "transfer_human",
        }
    run(body())


def test_rag_search(monkeypatch):
    async def fake_answer(query, sku=None):
        return {"answered": True, "answer": "测试答案", "chunks": []}

    async def body():
        monkeypatch.setattr("app.agent.tools.rag_service.answer", fake_answer)
        _, _, tools = await _tools("U001")
        result = await tools["rag_search"].ainvoke({"query": "这鞋偏大吗", "sku": "SKU1001"})
        assert result["success"] is True
        assert result["data"]["answered"] is True
        assert result["data"]["answer"] == "测试答案"
    run(body())


def test_query_order_success():
    async def body():
        _, _, tools = await _tools("U001")
        result = await tools["query_order"].ainvoke({"order_id": "ORD1001"})
        assert result["success"] is True
        assert result["data"]["order_id"] == "ORD1001"
        assert result["data"]["sku_id"] == "SKU1001"
    run(body())


def test_query_order_not_owned():
    async def body():
        _, _, tools = await _tools("U001")
        result = await tools["query_order"].ainvoke({"order_id": "ORD1003"})
        assert result["success"] is False
        assert result["reason"] == "NOT_FOUND"
    run(body())


def test_query_logistics_success():
    async def body():
        _, _, tools = await _tools("U001")
        result = await tools["query_logistics"].ainvoke({"order_id": "ORD1001"})
        assert result["success"] is True
        assert result["data"]["tracking_no"] == "LOG1001"
    run(body())


def test_query_product_success():
    async def body():
        _, _, tools = await _tools("U001")
        result = await tools["query_product"].ainvoke({"sku": "SKU1001"})
        assert result["success"] is True
        assert float(result["data"]["price"]) == 899.0
        assert result["data"]["stock"] == 120
    run(body())


def test_query_product_not_found():
    async def body():
        _, _, tools = await _tools("U001")
        result = await tools["query_product"].ainvoke({"sku": "SKU9999"})
        assert result["success"] is False
        assert result["reason"] == "NOT_FOUND"
    run(body())


def test_query_after_sale_success():
    async def body():
        _, _, tools = await _tools("U001")
        result = await tools["query_after_sale"].ainvoke({"order_id": "ORD1002"})
        assert result["success"] is True
        assert result["data"]["after_sales"][0]["after_sale_id"] == "AS1001"
    run(body())


def test_query_after_sale_empty():
    async def body():
        _, _, tools = await _tools("U001")
        result = await tools["query_after_sale"].ainvoke({"order_id": "ORD1007"})
        assert result["success"] is True
        assert result["data"]["after_sales"] == []
    run(body())


def test_list_user_orders():
    async def body():
        _, _, tools = await _tools("U001")
        result = await tools["list_user_orders"].ainvoke({})
        assert result["success"] is True
        assert result["data"]["total"] == 3
    run(body())


def test_create_ticket_create_and_reuse():
    async def body():
        async with async_session_factory() as session:
            conversation = await conversation_service.get_conversation(session, "U002")
            tools = {t.name: t for t in build_tools(session, "U002", conversation)}
            await session.execute(delete(Ticket).where(Ticket.user_id == "U002"))
            first = await tools["create_ticket"].ainvoke(
                {"type": "催发货", "description": "下单3天未发货", "order_id": "ORD1003"}
            )
            assert first["success"] is True
            assert first["data"]["reused"] is False
            second = await tools["create_ticket"].ainvoke(
                {"type": "催发货", "description": "再催一下", "order_id": "ORD1003"}
            )
            assert second["success"] is True
            assert second["data"]["reused"] is True
            await session.rollback()
    run(body())


def test_create_ticket_invalid_type():
    async def body():
        _, _, tools = await _tools("U002")
        with pytest.raises(ValidationError):
            await tools["create_ticket"].ainvoke({"type": "不存在的类型", "description": "x"})
    run(body())


def test_transfer_human_success():
    async def body():
        async with async_session_factory() as session:
            conversation = await conversation_service.get_conversation(session, "U002")
            tools = {t.name: t for t in build_tools(session, "U002", conversation)}
            await session.execute(delete(Ticket).where(Ticket.user_id == "U002"))
            conversation.status = ConversationStatus.AI_ACTIVE.value
            conversation.assigned_agent_id = None
            result = await tools["transfer_human"].ainvoke({"reason": "complaint"})
            assert result["success"] is True
            assert result["data"]["status"] == "WAITING_HUMAN"
            assert result["data"]["system_message_id"] is not None
            await session.rollback()
    run(body())


def test_transfer_human_invalid_reason():
    async def body():
        _, _, tools = await _tools("U002")
        with pytest.raises(ValidationError):
            await tools["transfer_human"].ainvoke({"reason": "not-a-reason"})
    run(body())