from langchain_core.messages import AIMessage


def _collect_tool_names(messages: list) -> list[str]:
    """按实际调用顺序收集所有 AIMessage.tool_calls 的工具名（保留调用顺序和重复项）。"""
    names: list[str] = []
    for message in messages:
        if isinstance(message, AIMessage):
            for call in getattr(message, "tool_calls", None) or []:
                name = call.get("name") if isinstance(call, dict) else getattr(call, "name", None)
                if name:
                    names.append(name)
    return names


_INTENT_BY_TOOL = {
    "transfer_human": "转人工",
    "create_ticket": "建单",
    "rag_search": "知识问答",
    "query_logistics": "物流查询",
    "query_order": "订单查询",
    "query_product": "商品查询",
    "query_after_sale": "售后查询",
    "list_user_orders": "订单列表查询",
}

_CLARIFY_MARKERS = (
    "请提供订单号",
    "请提供商品SKU",
    "请提供商品 SKU",
    "请提供具体",
    "请提供",
    "方便提供",
    "请告诉我",
    "请问您说的是",
    "请问您问的是",
    "请问是哪",
    "哪一笔订单",
    "哪双鞋",
    "哪个订单",
    "哪一款",
    "请确认",
)


def _looks_like_clarification(text: str) -> bool:
    if not text:
        return False
    return any(marker in text for marker in _CLARIFY_MARKERS)


def derive_intents_from_names(names: list[str], final_text: str = "") -> list[str]:
    intents = [_INTENT_BY_TOOL[name] for name in names if name in _INTENT_BY_TOOL]
    if intents:
        return intents
    return ["追问"] if _looks_like_clarification(final_text) else ["超范围/闲聊"]


def derive_intents(messages: list) -> list[str]:
    """按真实工具调用顺序推导意图列表（多意图全记录，不丢顺序）。"""
    names = _collect_tool_names(messages)
    final_text = ""
    for message in reversed(messages):
        if isinstance(message, AIMessage) and message.content:
            final_text = str(message.content)
            break
    return derive_intents_from_names(names, final_text)