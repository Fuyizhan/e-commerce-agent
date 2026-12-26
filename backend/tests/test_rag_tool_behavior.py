import os

import pytest
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage
from langchain_openai import ChatOpenAI

from app.agent.prompt import SYSTEM_PROMPT
from app.agent.tools import build_tools
from app.config import get_settings
from app.db import async_session_factory, engine
from app.services import conversation_service

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LLM_TESTS") != "1",
    reason="需要外部 DeepSeek / Embedding / Milvus，设置 RUN_LLM_TESTS=1 后运行",
)


def run(coro):
    import asyncio

    async def wrapper():
        try:
            return await coro
        finally:
            await engine.dispose()

    return asyncio.run(wrapper())


async def _ask(question: str):
    settings = get_settings()
    llm = ChatOpenAI(
        model=settings.deepseek_model,
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        temperature=0,
    )
    async with async_session_factory() as session:
        conversation = await conversation_service.get_conversation(session, "U001")
        tools = build_tools(session, "U001", conversation)
        agent = create_agent(llm, tools, system_prompt=SYSTEM_PROMPT)
        result = await agent.ainvoke({"messages": [HumanMessage(content=question)]})
        return result.get("messages", [])


def _rag_calls(messages) -> list[dict]:
    calls = []
    for message in messages:
        if isinstance(message, AIMessage):
            for call in getattr(message, "tool_calls", None) or []:
                if call.get("name") == "rag_search":
                    calls.append(call)
    return calls


def _final_answer(messages) -> str:
    for message in reversed(messages):
        if isinstance(message, AIMessage) and message.content:
            return str(message.content)
    return ""


def test_product_question_with_sku_passes_sku():
    async def body():
        messages = await _ask("SKU1002 尺码准吗？有什么科技配置")
        calls = _rag_calls(messages)
        assert calls, "商品问题应调用 rag_search"
        assert any(call["args"].get("sku") == "SKU1002" for call in calls)
        answer = _final_answer(messages)
        assert "碳板" in answer or "标准码" in answer

    run(body())


def test_policy_question_with_sku_does_not_pass_sku():
    async def body():
        messages = await _ask("SKU1002 的鞋子七天无理由怎么退？")
        calls = _rag_calls(messages)
        assert calls, "政策问题应调用 rag_search"
        assert all(not call["args"].get("sku") for call in calls)

    run(body())


def test_product_question_without_sku_does_not_guess():
    async def body():
        messages = await _ask("这双鞋偏大吗？")
        calls = _rag_calls(messages)
        assert not calls, "缺少 SKU 时不应猜 SKU 直接调用 rag_search"
        answer = _final_answer(messages)
        assert "SKU" in answer or "型号" in answer

    run(body())


def test_mixed_product_and_policy_splits_rag_calls():
    async def body():
        messages = await _ask("SKU1002 偏码吗？另外七天无理由怎么退？")
        calls = _rag_calls(messages)
        assert len(calls) >= 2, "商品问题与政策问题应分别检索"
        assert any(call["args"].get("sku") == "SKU1002" for call in calls)
        assert any(not call["args"].get("sku") for call in calls)

    run(body())

def test_rag_search_with_sku_excludes_policy_chunks():
    async def body():
        async with async_session_factory() as session:
            conversation = await conversation_service.get_conversation(session, "U001")
            tools = {t.name: t for t in build_tools(session, "U001", conversation)}
            result = await tools["rag_search"].ainvoke(
                {"query": "SKU1002 尺码准吗 有什么科技配置", "sku": "SKU1002"}
            )
        assert result["success"] is True
        chunks = result["data"]["chunks"]
        assert chunks
        assert all(chunk.get("related_sku") == "SKU1002" for chunk in chunks)

    run(body())