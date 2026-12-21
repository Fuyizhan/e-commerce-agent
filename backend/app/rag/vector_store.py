from pymilvus import (
    AnnSearchRequest,
    DataType,
    Function,
    FunctionType,
    MilvusClient,
    RRFRanker,
)

from langfuse import observe
from app.config import get_settings
from app.rag import embeddings

COLLECTION_NAME = "knowledge"
DENSE_DIM = 1024


def _client() -> MilvusClient:
    settings = get_settings()
    return MilvusClient(uri=f"http://{settings.milvus_host}:{settings.milvus_port}")


def ensure_knowledge_collection() -> None:
    client = _client()
    if client.has_collection(COLLECTION_NAME):
        return

    schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=False)
    schema.add_field("chunk_id", DataType.VARCHAR, is_primary=True, max_length=64)
    schema.add_field("content", DataType.VARCHAR, max_length=16384, enable_analyzer=True)
    schema.add_field("dense_vector", DataType.FLOAT_VECTOR, dim=DENSE_DIM)
    schema.add_field("sparse_vector", DataType.SPARSE_FLOAT_VECTOR)
    schema.add_field("category", DataType.VARCHAR, max_length=32)
    schema.add_field("related_sku", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("source", DataType.VARCHAR, max_length=64)

    # BM25 function 必须在 create_collection 之前加到 schema
    bm25_function = Function(
        name="bm25",
        function_type=FunctionType.BM25,
        input_field_names=["content"],
        output_field_names=["sparse_vector"],
    )
    schema.add_function(bm25_function)

    index_params = client.prepare_index_params()
    index_params.add_index(
        field_name="dense_vector",
        index_type="IVF_FLAT",
        metric_type="COSINE",
        params={"nlist": 128},
    )
    index_params.add_index(
        field_name="sparse_vector",
        index_type="SPARSE_INVERTED_INDEX",
        metric_type="BM25",
    )

    client.create_collection(
        collection_name=COLLECTION_NAME,
        schema=schema,
        index_params=index_params,
        enable_analyzer=True,
        analyzer_params={"type": "chinese"},
    )



def reset_collection() -> None:
    client = _client()
    if client.has_collection(COLLECTION_NAME):
        client.drop_collection(COLLECTION_NAME)
    ensure_knowledge_collection()


def insert_chunks(rows: list[dict]) -> None:
    ensure_knowledge_collection()
    client = _client()
    if rows:
        client.insert(collection_name=COLLECTION_NAME, data=rows)


@observe(as_type="retriever", name="rag_hybrid_retrieve")
def search(query: str, sku: str | None = None, top_k: int = 4) -> list[dict]:
    """
    混合检索：dense + BM25 sparse + RRF 融合。
    query 是用户问题原文（BM25 用原始文本）。
    """
    ensure_knowledge_collection()
    client = _client()
    query_embedding = embeddings.embed_text(query)

    filter_expr = ""
    if sku:
        # 商品知识按 SKU 过滤，同时保留全局政策/FAQ（related_sku 为空）
        filter_expr = f'related_sku == "{sku}" or related_sku == ""'

    dense_req = AnnSearchRequest(
        data=[query_embedding],
        anns_field="dense_vector",
        param={"metric_type": "COSINE", "params": {"nprobe": 16}},
        limit=top_k,
        expr=filter_expr,
    )
    sparse_req = AnnSearchRequest(
        data=[query],
        anns_field="sparse_vector",
        param= {"metric_type": "BM25"},
        limit=top_k,
        expr=filter_expr,
    )

    ranker = RRFRanker(60)
    results = client.hybrid_search(
        collection_name=COLLECTION_NAME,
        reqs=[dense_req, sparse_req],
        ranker=ranker,
        limit=top_k,
        output_fields=["chunk_id", "content", "category", "related_sku", "source"],
    )

    hits = results[0] if results else []
    return [
        {
            "chunk_id": h["entity"]["chunk_id"],
            "content": h["entity"]["content"],
            "category": h["entity"]["category"],
            "source": h["entity"]["source"],
            "related_sku": h["entity"].get("related_sku"),
            "score": h["distance"],
        }
        for h in hits
    ]


def list_chunks(limit: int = 100, offset: int = 0) -> list[dict]:
    
    ensure_knowledge_collection()
    client = _client()
    return client.query(
        collection_name=COLLECTION_NAME,
        filter="",
        output_fields=["chunk_id", "content", "category", "related_sku", "source"],
        limit=limit,
        offset=offset,
    )


def delete_chunk(chunk_id: str) -> None:
    client = _client()
    client.delete(collection_name=COLLECTION_NAME, filter=f'chunk_id == "{chunk_id}"')