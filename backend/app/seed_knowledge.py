from app.rag import service as rag_service
from app.rag import vector_store

CHUNKS = [
    {
        "chunk_id": "qa-001",
        "content": "问：怎么查询物流进度？答：提供订单号，客服会为您查询承运商、当前节点和预计送达时间。",
        "category": "FAQ",
        "related_sku": None,
        "source": "常见问答",
    },
    {
        "chunk_id": "sku1001-tech",
        "content": "SKU1001 锋速篮球鞋采用缓震回弹中底，防滑耐磨外底，适合快速启动与变向。",
        "category": "商品知识",
        "related_sku": "SKU1001",
        "source": "科技配置",
    },
    {
        "chunk_id": "sku1001-fit",
        "content": "SKU1001 锋速篮球鞋版型偏大半码，建议脚宽或正常脚型买小半码。",
        "category": "商品知识",
        "related_sku": "SKU1001",
        "source": "版型尺码",
    },
    {
        "chunk_id": "sku1002-tech",
        "content": "SKU1002 疾风篮球鞋采用轻质碳板，快速响应，标准码。",
        "category": "商品知识",
        "related_sku": "SKU1002",
        "source": "科技配置",
    },
    {
        "chunk_id": "sku1004-fit",
        "content": "SKU1004 磐石篮球鞋版型偏小半码，建议买大半码。",
        "category": "商品知识",
        "related_sku": "SKU1004",
        "source": "版型尺码",
    },
    {
        "chunk_id": "policy-7day",
        "content": "七天无理由退货：商品保持完好、不影响二次销售，可在签收后七天内申请。",
        "category": "政策",
        "related_sku": None,
        "source": "七天无理由",
    },
    {
        "chunk_id": "policy-freight",
        "content": "运费险：符合条件的订单在发生退换货时可申请运费险理赔。",
        "category": "政策",
        "related_sku": None,
        "source": "运费险",
    },
    {
        "chunk_id": "policy-no",
        "content": "以下情形不支持七天无理由：已穿着使用影响二次销售、吊牌损坏、定制商品等。",
        "category": "政策",
        "related_sku": None,
        "source": "不支持情形",
    },
]


def seed_knowledge() -> None:
    vector_store.reset_collection()
    for chunk in CHUNKS:
        rag_service.create_chunk(
            chunk_id=chunk["chunk_id"],
            content=chunk["content"],
            category=chunk["category"],
            related_sku=chunk["related_sku"],
            source=chunk["source"],
        )
    print(f"seeded {len(CHUNKS)} knowledge chunks")


def main() -> None:
    seed_knowledge()


if __name__ == "__main__":
    main()