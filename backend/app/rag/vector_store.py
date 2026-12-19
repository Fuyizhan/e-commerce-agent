from pymilvus import DataType, MilvusClient

from app.config import get_settings

COLLECTION_NAME = "knowledge"
DENSE_DIM = 1024


def ensure_knowledge_collection() -> None:
    settings = get_settings()
    client = MilvusClient(uri=f"http://{settings.milvus_host}:{settings.milvus_port}")

    if client.has_collection(COLLECTION_NAME):
        return

    schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=False)
    schema.add_field("chunk_id", DataType.VARCHAR, is_primary=True, max_length=64)
    schema.add_field("content", DataType.VARCHAR, max_length=16384)
    schema.add_field("dense_vector", DataType.FLOAT_VECTOR, dim=DENSE_DIM)
    schema.add_field("sparse_vector", DataType.SPARSE_FLOAT_VECTOR)
    schema.add_field("category", DataType.VARCHAR, max_length=32)
    schema.add_field("related_sku", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("source", DataType.VARCHAR, max_length=64)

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
        metric_type="IP",
    )

    client.create_collection(
        collection_name=COLLECTION_NAME,
        schema=schema,
        index_params=index_params,
        enable_analyzer=True,
        analyzer_params={"type": "chinese"},
    )

    # TODO(P4): 在确认 pymilvus 与 Milvus server 版本一致后，
    # 通过 BM25 function / add_function_field 绑定 content -> sparse_vector。
    # P1 仅创建集合结构，不写入数据。