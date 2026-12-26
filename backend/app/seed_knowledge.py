from app.rag import service as rag_service
from app.rag import vector_store

CHUNKS = [
    # ==================== 商品知识 - SKU1001 锋速 ====================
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
        "chunk_id": "sku1001-scene",
        "content": "SKU1001 锋速篮球鞋适合外场和室内场地，主打快速启动与变向，适合后卫与锋线球员。",
        "category": "商品知识",
        "related_sku": "SKU1001",
        "source": "适用场景",
    },
    {
        "chunk_id": "sku1001-mat",
        "content": "SKU1001 锋速篮球鞋采用透气网面鞋身与耐磨橡胶外底，兼顾透气与耐磨。",
        "category": "商品知识",
        "related_sku": "SKU1001",
        "source": "材质",
    },
    # ==================== 商品知识 - SKU1002 疾风 ====================
    {
        "chunk_id": "sku1002-tech",
        "content": "SKU1002 疾风篮球鞋采用轻质碳板，快速响应，标准码。",
        "category": "商品知识",
        "related_sku": "SKU1002",
        "source": "科技配置",
    },
    {
        "chunk_id": "sku1002-fit",
        "content": "SKU1002 疾风篮球鞋为标准码，不偏码，按平时穿着尺码选择即可。",
        "category": "商品知识",
        "related_sku": "SKU1002",
        "source": "版型尺码",
    },
    {
        "chunk_id": "sku1002-scene",
        "content": "SKU1002 疾风篮球鞋轻量灵活，适合快攻型后卫和外场实战。",
        "category": "商品知识",
        "related_sku": "SKU1002",
        "source": "适用场景",
    },
    {
        "chunk_id": "sku1002-mat",
        "content": "SKU1002 疾风篮球鞋采用轻质合成革鞋面，减轻整体重量。",
        "category": "商品知识",
        "related_sku": "SKU1002",
        "source": "材质",
    },
    # ==================== 商品知识 - SKU1003 凌云 ====================
    {
        "chunk_id": "sku1003-tech",
        "content": "SKU1003 凌云篮球鞋采用透气网面设计，适合外场，主打透气与轻量。",
        "category": "商品知识",
        "related_sku": "SKU1003",
        "source": "科技配置",
    },
    {
        "chunk_id": "sku1003-fit",
        "content": "SKU1003 凌云篮球鞋为标准码，不偏码，按平时尺码选择即可。",
        "category": "商品知识",
        "related_sku": "SKU1003",
        "source": "版型尺码",
    },
    {
        "chunk_id": "sku1003-scene",
        "content": "SKU1003 凌云篮球鞋适合夏季外场，透气性好，适合轻量型后卫。",
        "category": "商品知识",
        "related_sku": "SKU1003",
        "source": "适用场景",
    },
    {
        "chunk_id": "sku1003-mat",
        "content": "SKU1003 凌云篮球鞋采用透气网布鞋面与橡胶外底。",
        "category": "商品知识",
        "related_sku": "SKU1003",
        "source": "材质",
    },
    # ==================== 商品知识 - SKU1004 磐石 ====================
    {
        "chunk_id": "sku1004-tech",
        "content": "SKU1004 磐石篮球鞋采用强支撑高帮设计，提供稳定保护。",
        "category": "商品知识",
        "related_sku": "SKU1004",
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
        "chunk_id": "sku1004-scene",
        "content": "SKU1004 磐石篮球鞋为高帮护踝款，适合内线球员和对抗强度大的实战。",
        "category": "商品知识",
        "related_sku": "SKU1004",
        "source": "适用场景",
    },
    {
        "chunk_id": "sku1004-mat",
        "content": "SKU1004 磐石篮球鞋采用加固合成革鞋面与橡胶外底。",
        "category": "商品知识",
        "related_sku": "SKU1004",
        "source": "材质",
    },
    # ==================== 商品知识 - SKU1005 飞影 ====================
    {
        "chunk_id": "sku1005-tech",
        "content": "SKU1005 飞影篮球鞋采用全掌气垫，旗舰配置，缓震性能突出。",
        "category": "商品知识",
        "related_sku": "SKU1005",
        "source": "科技配置",
    },
    {
        "chunk_id": "sku1005-fit",
        "content": "SKU1005 飞影篮球鞋为标准码，不偏码，按平时尺码选择即可。",
        "category": "商品知识",
        "related_sku": "SKU1005",
        "source": "版型尺码",
    },
    {
        "chunk_id": "sku1005-scene",
        "content": "SKU1005 飞影篮球鞋为旗舰款，适合高强度实战和全位置球员。",
        "category": "商品知识",
        "related_sku": "SKU1005",
        "source": "适用场景",
    },
    {
        "chunk_id": "sku1005-mat",
        "content": "SKU1005 飞影篮球鞋采用飞织鞋面与碳板外底。",
        "category": "商品知识",
        "related_sku": "SKU1005",
        "source": "材质",
    },
    # ==================== 商品知识 - SKU1006 疾影 ====================
    {
        "chunk_id": "sku1006-tech",
        "content": "SKU1006 疾影篮球鞋采用缓震中底，主打轻量实战。",
        "category": "商品知识",
        "related_sku": "SKU1006",
        "source": "科技配置",
    },
    {
        "chunk_id": "sku1006-fit",
        "content": "SKU1006 疾影篮球鞋版型偏大半码，建议买小半码。",
        "category": "商品知识",
        "related_sku": "SKU1006",
        "source": "版型尺码",
    },
    {
        "chunk_id": "sku1006-scene",
        "content": "SKU1006 疾影篮球鞋适合轻量实战，适合后卫和外场。",
        "category": "商品知识",
        "related_sku": "SKU1006",
        "source": "适用场景",
    },
    {
        "chunk_id": "sku1006-mat",
        "content": "SKU1006 疾影篮球鞋采用透气网面鞋身。",
        "category": "商品知识",
        "related_sku": "SKU1006",
        "source": "材质",
    },
    # ==================== 商品知识 - SKU1007 旧款（下架） ====================
    {
        "chunk_id": "sku1007-tech",
        "content": "SKU1007 旧款篮球鞋为经典款，采用基础缓震中底。",
        "category": "商品知识",
        "related_sku": "SKU1007",
        "source": "科技配置",
    },
    {
        "chunk_id": "sku1007-fit",
        "content": "SKU1007 旧款篮球鞋为标准码，不偏码。",
        "category": "商品知识",
        "related_sku": "SKU1007",
        "source": "版型尺码",
    },
    # ==================== 政策 ====================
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
    {
        "chunk_id": "policy-exchange",
        "content": "换货政策：签收后 7 天内、商品保持完好可申请换货；尺码不合可申请换码，需保持吊牌完好。",
        "category": "政策",
        "related_sku": None,
        "source": "换货政策",
    },
    {
        "chunk_id": "policy-refund-only",
        "content": "仅退款规则：未发货、未收到货、少件等场景可申请仅退款，无需寄回商品。",
        "category": "政策",
        "related_sku": None,
        "source": "仅退款",
    },
    {
        "chunk_id": "policy-quality",
        "content": "质量问题处理：签收后 30 天内出现开胶、断底、明显瑕疵等质量问题，可申请退换或维修，需提供照片凭证。",
        "category": "政策",
        "related_sku": None,
        "source": "质量问题",
    },
    {
        "chunk_id": "policy-ship",
        "content": "发货物流政策：现货商品 48 小时内发货，默认顺丰/中通/圆通；偏远地区可能延迟 1-2 天。",
        "category": "政策",
        "related_sku": None,
        "source": "发货物流",
    },
    {
        "chunk_id": "policy-process",
        "content": "退换货流程：申请退货/换货 → 商家审核 → 寄回商品 → 商家验货 → 退款或换新发出，全程约 3-7 个工作日。",
        "category": "政策",
        "related_sku": None,
        "source": "退换货流程",
    },
    {
        "chunk_id": "policy-refund-time",
        "content": "退款时效：退款审核通过后 1-3 个工作日退回原支付账户，具体到账时间以银行/支付平台为准。",
        "category": "政策",
        "related_sku": None,
        "source": "退款时效",
    },
    {
        "chunk_id": "policy-invoice",
        "content": "发票政策：支持电子发票，下单时备注开票信息，3 个工作日内开具并发送至预留邮箱。",
        "category": "政策",
        "related_sku": None,
        "source": "发票政策",
    },
    {
        "chunk_id": "policy-price",
        "content": "价保政策：本店不支持价保/补差价，商品价格以下单时实际支付价格为准。",
        "category": "政策",
        "related_sku": None,
        "source": "价保政策",
    },
    # ==================== FAQ ====================
    {
        "chunk_id": "qa-001",
        "content": "问：怎么查询物流进度？答：提供订单号，客服会为您查询承运商、当前节点和预计送达时间。",
        "category": "FAQ",
        "related_sku": None,
        "source": "常见问答",
    },
    {
        "chunk_id": "qa-002",
        "content": "问：怎么查询订单状态？答：提供订单号，客服会为您查询订单状态、商品和金额。",
        "category": "FAQ",
        "related_sku": None,
        "source": "常见问答",
    },
    {
        "chunk_id": "qa-003",
        "content": "问：怎么查库存和尺码？答：提供商品 SKU 或型号，客服会为您查询库存、可选尺码和价格。",
        "category": "FAQ",
        "related_sku": None,
        "source": "常见问答",
    },
    {
        "chunk_id": "qa-004",
        "content": "问：怎么申请退货？答：提供订单号，客服会为您登记退货申请，审核后按退换货流程处理。",
        "category": "FAQ",
        "related_sku": None,
        "source": "常见问答",
    },
    {
        "chunk_id": "qa-005",
        "content": "问：怎么转人工客服？答：点击页面顶部“转人工”按钮，或直接说“转人工”，系统会为您排队接入人工客服。",
        "category": "FAQ",
        "related_sku": None,
        "source": "常见问答",
    },
    {
        "chunk_id": "qa-006",
        "content": "问：客服服务时间是什么时候？答：在线客服每天 9:00-22:00 提供服务，人工客服接入可能需要排队。",
        "category": "FAQ",
        "related_sku": None,
        "source": "常见问答",
    },
    {
        "chunk_id": "qa-007",
        "content": "问：支持哪些支付方式？答：支付方式以订单结算页为准，本客服暂不处理支付问题，如有支付异常请联系人工客服。",
        "category": "FAQ",
        "related_sku": None,
        "source": "常见问答",
    },
    {
        "chunk_id": "qa-008",
        "content": "问：商品是正品吗？答：本店所售商品均为官方正品，支持官方渠道验真，请放心购买。",
        "category": "FAQ",
        "related_sku": None,
        "source": "常见问答",
    },
    {
        "chunk_id": "qa-009",
        "content": "问：多久能发货？答：现货商品一般 48 小时内发货，大促期间可能延迟，具体以订单页为准。",
        "category": "FAQ",
        "related_sku": None,
        "source": "常见问答",
    },
    {
        "chunk_id": "qa-010",
        "content": "问：能修改收货地址吗？答：订单未发货前可联系人工客服协助修改地址，已发货订单无法修改，建议转人工处理。",
        "category": "FAQ",
        "related_sku": None,
        "source": "常见问答",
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