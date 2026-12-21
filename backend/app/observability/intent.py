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


def derive_intents_from_names(names: list[str]) -> list[str]:
    intents = [_INTENT_BY_TOOL[name] for name in names if name in _INTENT_BY_TOOL]
    return intents or ["超范围/闲聊"]


def derive_intents(messages: list) -> list[str]:
    """按真实工具调用顺序推导意图列表（多意图全记录，不丢顺序）。"""
    return derive_intents_from_names(_collect_tool_names(messages))