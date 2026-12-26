import json
import logging
from collections.abc import AsyncIterator

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, ToolMessage
from langchain_openai import ChatOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.prompt import SYSTEM_PROMPT
from app.agent.tools import build_tools
from app.config import get_settings
from app.db.models import Conversation
from app.observability.intent import derive_intents_from_names
from app.observability.langfuse import get_callback_handler
from app.services import conversation_service

logger = logging.getLogger(__name__)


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


def _content_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "".join(parts)
    return ""


async def _stream_events(agent, history_messages: list, config: dict) -> AsyncIterator[dict]:
    tool_names: list[str] = []
    seen_call_ids: set[str] = set()
    reply_parts: list[str] = []
    terminal: dict | None = None

    async for chunk, metadata in agent.astream(
        {"messages": history_messages},
        stream_mode="messages",
        config=config,
    ):
        if isinstance(chunk, AIMessageChunk):
            # 只流主 Agent 的 model 节点，过滤 rag_search 等工具内部 LLM 的片段
            if metadata.get("langgraph_node") != "model":
                continue

            raw_calls = (
                getattr(chunk, "tool_call_chunks", None)
                or getattr(chunk, "tool_calls", None)
                or []
            )
            for call in raw_calls:
                name = call.get("name") if isinstance(call, dict) else getattr(call, "name", None)
                call_id = call.get("id") if isinstance(call, dict) else getattr(call, "id", None)
                if name:
                    key = call_id or f"{len(tool_names)}:{name}"
                    if key not in seen_call_ids:
                        seen_call_ids.add(key)
                        tool_names.append(name)

            text = _content_text(getattr(chunk, "content", ""))
            if text:
                reply_parts.append(text)
                yield {"type": "delta", "content": text}

        elif isinstance(chunk, ToolMessage) and _is_transfer_success(chunk):
            try:
                terminal = json.loads(chunk.content).get("data") or {}
            except (TypeError, json.JSONDecodeError):
                terminal = {}
            break

    final_text = "".join(reply_parts)
    intents = derive_intents_from_names(tool_names, final_text)
    if terminal is not None:
        yield {"type": "transfer", "data": terminal, "intents": intents}
    else:
        yield {"type": "summary", "text": final_text, "intents": intents}


async def run_agent(
    session: AsyncSession,
    conversation: Conversation,
    user_id: str,
    trace_id: str | None = None,
    case_id: str | None = None,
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
    config = {"callbacks": [handler]} if handler is not None else {}

    async def emit():
        if handler is not None:
            from langfuse import get_client, propagate_attributes

            langfuse = get_client()
            trace_metadata = {"case_id": case_id} if case_id else {}
            trace_context = {"trace_id": trace_id} if trace_id else None
            logger.info("run_agent start conversation_id=%s", conversation.conversation_id)
            with propagate_attributes(
                user_id=user_id,
                session_id=conversation.conversation_id,
                trace_name="run_agent",
                metadata=trace_metadata,
            ):
                with langfuse.start_as_current_observation(
                    name="run_agent",
                    as_type="agent",
                    input={
                        "user_id": user_id,
                        "conversation_id": conversation.conversation_id,
                    },
                    trace_context=trace_context,
                ) as span:
                    async for event in _stream_events(agent, history_messages, config):
                        if event["type"] == "summary":
                            intents = event["intents"]
                            span.update(
                                metadata={"intents": intents},
                                output={"intents": intents, "text": event["text"]},
                            )
                            logger.info("run_agent complete intents=%s", intents)
                            yield {"type": "done_text", "text": event["text"], "intents": intents}
                        elif event["type"] == "transfer":
                            intents = event.get("intents") or ["转人工"]
                            span.update(
                                metadata={"intents": intents},
                                output={"intents": intents, "status": "WAITING_HUMAN"},
                            )
                            logger.info("run_agent transfer intents=%s", intents)
                            yield event
                        else:
                            yield event
        else:
            async for event in _stream_events(agent, history_messages, config):
                if event["type"] == "summary":
                    yield {
                        "type": "done_text",
                        "text": event["text"],
                        "intents": event["intents"],
                    }
                else:
                    yield event

    async for event in emit():
        yield event