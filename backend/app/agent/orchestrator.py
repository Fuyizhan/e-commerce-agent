import json
from collections.abc import AsyncIterator

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_openai import ChatOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.prompt import SYSTEM_PROMPT
from app.agent.tools import build_tools
from app.config import get_settings
from app.db.models import Conversation
from app.observability.intent import derive_intents
from app.observability.langfuse import get_callback_handler
from app.services import conversation_service


def _is_transfer_success(message) -> bool:
    if not isinstance(message, ToolMessage):
        return False
    if message.name != "transfer_human":
        return False
    try:
        data = json.loads(message.content)
        return bool(data.get("success"))
    except (TypeError, json.JSONDecodeError):
        return False


async def run_agent(
    session: AsyncSession,
    conversation: Conversation,
    user_id: str,
) -> AsyncIterator[dict]:
    settings = get_settings()
    llm = ChatOpenAI(
        model=settings.deepseek_model,
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        temperature=0,
    )

    tools = build_tools(session, user_id, conversation)
    agent = create_agent(llm, tools, system_prompt=SYSTEM_PROMPT)

    history = await conversation_service.list_messages(session, conversation.conversation_id)
    history_messages = []
    for item in history[-20:]:
        if item.sender_type == "user":
            history_messages.append(HumanMessage(content=item.content))
        elif item.sender_type in ("agent", "human"):
            history_messages.append(AIMessage(content=item.content))

    handler = get_callback_handler()
    config = {}
    if handler is not None:
        config = {
            "callbacks": [handler],
            "metadata": {
                "langfuse_session_id": conversation.conversation_id,
                "langfuse_user_id": user_id,
                "langfuse_tags": ["v1"],
            },
        }
    result = await agent.ainvoke({"messages": history_messages}, config=config)
    messages = result.get("messages", [])
    intents = derive_intents(messages)

    terminal: dict | None = None
    final_text = ""
    for message in reversed(messages):
        if _is_transfer_success(message):
            try:
                terminal = json.loads(message.content).get("data") or {}
            except (TypeError, json.JSONDecodeError):
                terminal = {}
            break

    if terminal is None:
        for message in reversed(messages):
            if isinstance(message, AIMessage) and message.content:
                final_text = message.content
                break

    if terminal is not None:
        yield {"type": "transfer", "data": terminal}
    else:
        if final_text:
            yield {"type": "delta", "content": final_text}
        yield {"type": "done_text", "text": final_text, "intents": intents}