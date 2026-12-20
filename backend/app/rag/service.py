from langchain_openai import ChatOpenAI

from app.config import get_settings
from app.rag import embeddings, vector_store

_PROMPT = """你是篮球鞋电商客服的知识问答助手。请只根据以下知识片段回答用户问题，不得编造。
知识片段：
{context}

用户问题：{query}

如果知识片段不足以回答，请回复“知识片段不足”。"""


def _build_llm():
    settings = get_settings()
    return ChatOpenAI(
        model=settings.deepseek_model,
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        temperature=0,
    )


async def answer(query: str, sku: str | None = None) -> dict:
    chunks = vector_store.search(query, sku=sku, top_k=4)

    if not chunks:
        return {"answered": False, "answer": "暂未查到与您问题相关的准确信息", "chunks": []}

    context = "\n\n".join(
        f"[{c['source']}]\n{c['content']}" for c in chunks
    )
    llm = _build_llm()
    prompt = _PROMPT.format(context=context, query=query)
    response = await llm.ainvoke(prompt)
    answer_text = (response.content or "").strip()

    if "知识片段不足" in answer_text:
        return {"answered": False, "answer": "暂未查到与您问题相关的准确信息", "chunks": chunks}

    return {"answered": True, "answer": answer_text, "chunks": chunks}


def create_chunk(
    *,
    chunk_id: str,
    content: str,
    category: str,
    related_sku: str | None = None,
    source: str = "",
) -> None:
    vector = embeddings.embed_text(content)
    vector_store.insert_chunks(
        [
            {
                "chunk_id": chunk_id,
                "content": content,
                "dense_vector": vector,
                "category": category,
                "related_sku": related_sku or "",
                "source": source,
            }
        ]
    )


def list_chunks(limit: int = 100, offset: int = 0) -> list[dict]:
    return vector_store.list_chunks(limit=limit, offset=offset)


def delete_chunk(chunk_id: str) -> None:
    vector_store.delete_chunk(chunk_id)