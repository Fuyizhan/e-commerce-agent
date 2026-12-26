import asyncio
from datetime import datetime, timedelta, timezone

from app.core.security import hash_password
from app.db import async_session_factory
from app.db.enums import ConversationStatus
from app.db.models import AfterSale, Agent, Conversation, Logistics, Order, Product, User

_DEFAULT_PASSWORD = "123456"


def _dt(days_ago: int, hour: int = 12) -> datetime:
    base = datetime(2026, 12, 1, hour, 0, 0, tzinfo=timezone.utc)
    return base + timedelta(days=days_ago)


async def seed() -> None:
    async with async_session_factory() as session:
        if (await session.get(User, "U001")) is not None:
            # 已有 seed —— 检查新数据，缺则补插（增量幂等）
            await _seed_increment(session)
            await session.commit()
            print("seed already applied, increment checked")
            return

        users = [
            User(user_id="U001", nickname="张三", account="zhangsan", password=hash_password(_DEFAULT_PASSWORD)),
            User(user_id="U002", nickname="李四", account="lisi", password=hash_password(_DEFAULT_PASSWORD)),
            User(user_id="U003", nickname="王五", account="wangwu", password=hash_password(_DEFAULT_PASSWORD)),
        ]
        agents = [
            Agent(agent_id="A001", name="客服小李", account="agent1", password=hash_password(_DEFAULT_PASSWORD), role="agent"),
            Agent(agent_id="A002", name="客服小张", account="agent2", password=hash_password(_DEFAULT_PASSWORD), role="agent"),
            Agent(agent_id="A003", name="客服小王", account="agent3", password=hash_password(_DEFAULT_PASSWORD), role="agent"),
        ]
        products = [
            Product(sku_id="SKU1001", product_name="锋速篮球鞋", brand="BALLER", colorway="白黑",
                    price=899.00, stock=120, size_list=["40", "41", "42", "43", "44"],
                    fit_desc="偏大半码", tech_desc="缓震回弹中底，防滑耐磨外底", status="在售"),
            Product(sku_id="SKU1002", product_name="疾风篮球鞋", brand="BALLER", colorway="黑红",
                    price=1099.00, stock=0, size_list=["40", "41", "42", "43", "44"],
                    fit_desc="标准码", tech_desc="轻质碳板，快速响应", status="缺货"),
            Product(sku_id="SKU1003", product_name="凌云篮球鞋", brand="BALLER", colorway="蓝白",
                    price=799.00, stock=80, size_list=["39", "40", "41", "42", "43"],
                    fit_desc="标准码", tech_desc="透气网面，适合外场", status="在售"),
            Product(sku_id="SKU1004", product_name="磐石篮球鞋", brand="BALLER", colorway="灰绿",
                    price=999.00, stock=50, size_list=["40", "41", "42", "43", "44"],
                    fit_desc="偏小半码", tech_desc="强支撑高帮，稳定保护", status="在售"),
            Product(sku_id="SKU1005", product_name="飞影篮球鞋", brand="BALLER", colorway="黑金",
                    price=1199.00, stock=30, size_list=["41", "42", "43", "44"],
                    fit_desc="标准码", tech_desc="全掌气垫，旗舰配置", status="在售"),
        ]
        orders = [
            Order(order_id="ORD1001", user_id="U001", sku_id="SKU1001", product_name="锋速篮球鞋",
                  size="43", amount=899.00, order_status="已发货", create_time=_dt(1, 10),
                  pay_time=_dt(1, 10), ship_time=_dt(2, 9), receiver_address="广东省广州市天河区"),
            Order(order_id="ORD1002", user_id="U001", sku_id="SKU1002", product_name="疾风篮球鞋",
                  size="42", amount=1099.00, order_status="已签收", create_time=_dt(5, 11),
                  pay_time=_dt(5, 11), ship_time=_dt(6, 9), receiver_address="广东省广州市海珠区"),
            Order(order_id="ORD1003", user_id="U002", sku_id="SKU1003", product_name="凌云篮球鞋",
                  size="41", amount=799.00, order_status="已发货", create_time=_dt(2, 14),
                  pay_time=_dt(2, 14), ship_time=_dt(3, 10), receiver_address="北京市朝阳区"),
            Order(order_id="ORD1004", user_id="U002", sku_id="SKU1004", product_name="磐石篮球鞋",
                  size="44", amount=999.00, order_status="待发货", create_time=_dt(0, 9),
                  pay_time=_dt(0, 9), ship_time=None, receiver_address="北京市海淀区"),
            Order(order_id="ORD1005", user_id="U003", sku_id="SKU1005", product_name="飞影篮球鞋",
                  size="42", amount=1199.00, order_status="已取消", create_time=_dt(4, 15),
                  pay_time=None, ship_time=None, receiver_address="上海市浦东新区"),
            Order(order_id="ORD1006", user_id="U003", sku_id="SKU1001", product_name="锋速篮球鞋",
                  size="40", amount=899.00, order_status="已发货", create_time=_dt(3, 13),
                  pay_time=_dt(3, 13), ship_time=_dt(4, 9), receiver_address="上海市徐汇区"),
        ]
        logistics = [
            Logistics(tracking_no="LOG1001", order_id="ORD1001", carrier="顺丰速运",
                      logistics_status="已发货", current_node="广州转运中心",
                      trace=[{"time": "2026-12-02 09:30", "node": "已揽收"},
                             {"time": "2026-12-02 18:00", "node": "广州转运中心"}],
                      estimated_delivery=_dt(8, 18)),
            Logistics(tracking_no="LOG1002", order_id="ORD1002", carrier="中通快递",
                      logistics_status="已签收", current_node="已签收",
                      trace=[{"time": "2026-12-06 09:00", "node": "已揽收"},
                             {"time": "2026-12-08 14:00", "node": "已签收"}],
                      estimated_delivery=_dt(10, 18)),
            Logistics(tracking_no="LOG1003", order_id="ORD1003", carrier="圆通速递",
                      logistics_status="已发货", current_node="北京转运中心",
                      trace=[{"time": "2026-12-03 10:00", "node": "已揽收"},
                             {"time": "2026-12-03 20:00", "node": "北京转运中心"}],
                      estimated_delivery=_dt(9, 18)),
            Logistics(tracking_no="LOG1004", order_id="ORD1006", carrier="顺丰速运",
                      logistics_status="已发货", current_node="上海转运中心",
                      trace=[{"time": "2026-12-04 09:00", "node": "已揽收"},
                             {"time": "2026-12-04 19:00", "node": "上海转运中心"}],
                      estimated_delivery=_dt(11, 18)),
        ]
        after_sales = [
            AfterSale(after_sale_id="AS1001", order_id="ORD1002", user_id="U001", type="退货退款",
                      reason="鞋子尺码不合适", apply_time=_dt(7, 10), as_status="退货退款中",
                      refund_amount=1099.00, refund_progress="已退回，等待商家验收"),
            AfterSale(after_sale_id="AS1002", order_id="ORD1003", user_id="U002", type="质量问题",
                      reason="鞋面开胶", apply_time=_dt(6, 11), as_status="待审核",
                      refund_amount=None, refund_progress="已提交质量投诉，等待审核"),
            AfterSale(after_sale_id="AS1003", order_id="ORD1006", user_id="U003", type="少件",
                      reason="少发一双鞋垫", apply_time=_dt(5, 12), as_status="审核通过",
                      refund_amount=30.00, refund_progress="少件审核通过，等待退款"),
        ]
        now = datetime.now(timezone.utc)
        conversations = [
            Conversation(conversation_id="C001", user_id="U001", status=ConversationStatus.AI_ACTIVE.value,
                         last_user_message_at=now, last_active_at=now, created_at=now),
            Conversation(conversation_id="C002", user_id="U002", status=ConversationStatus.AI_ACTIVE.value,
                         last_user_message_at=now, last_active_at=now, created_at=now),
            Conversation(conversation_id="C003", user_id="U003", status=ConversationStatus.ENDED.value,
                         last_user_message_at=now - timedelta(hours=1),
                         last_active_at=now - timedelta(hours=1),
                         ended_at=now, created_at=now - timedelta(days=1)),
        ]

        session.add_all(users)
        session.add_all(agents)
        session.add_all(products)
        await session.flush()

        session.add_all(orders)
        await session.flush()

        session.add_all(logistics)
        session.add_all(after_sales)
        await session.flush()

        session.add_all(conversations)
        await session.flush()

        # 首次插入完，也把增量数据一起插（避免首次 seed 后新数据缺）
        await _seed_increment(session)
        await session.commit()
        print("seed applied")


async def _seed_increment(session) -> None:
    """增量补数据（幂等）：每条查不到才插。加新数据就加在这里。"""

    # ---- 新用户 U004（无订单用户，测“订单列表为空”）----
    if (await session.get(User, "U004")) is None:
        session.add(User(user_id="U004", nickname="赵六", account="zhaoliu",
                         password=hash_password(_DEFAULT_PASSWORD)))

    # ---- 新商品：低库存 / 下架 ----
    if (await session.get(Product, "SKU1006")) is None:
        session.add(Product(
            sku_id="SKU1006", product_name="疾影篮球鞋", brand="BALLER", colorway="黑白",
            price=899.00, stock=2, size_list=["40", "41", "42", "43", "44"],
            fit_desc="偏大半码", tech_desc="缓震中底，轻量实战", status="在售",
        ))
    if (await session.get(Product, "SKU1007")) is None:
        session.add(Product(
            sku_id="SKU1007", product_name="旧款篮球鞋", brand="BALLER", colorway="灰",
            price=599.00, stock=0, size_list=["40", "41", "42", "43"],
            fit_desc="标准码", tech_desc="经典款", status="下架",
        ))

    # ---- 新订单：已发货（配派送中物流）----
    if (await session.get(Order, "ORD1007")) is None:
        session.add(Order(
            order_id="ORD1007", user_id="U001", sku_id="SKU1001", product_name="锋速篮球鞋",
            size="42", amount=899.00, order_status="已发货",
            create_time=_dt(2, 10), pay_time=_dt(2, 10), ship_time=_dt(3, 9),
            receiver_address="广东省广州市天河区",
        ))

    # ---- 新物流：派送中（关联 ORD1007）----
    if (await session.get(Logistics, "LOG1005")) is None:
        session.add(Logistics(
            tracking_no="LOG1005", order_id="ORD1007", carrier="顺丰速运",
            logistics_status="派送中", current_node="广州派送中",
            trace=[
                {"time": "2026-12-03 09:00", "node": "已揽收"},
                {"time": "2026-12-04 08:00", "node": "广州转运中心"},
                {"time": "2026-12-05 09:00", "node": "派送中"},
            ],
            estimated_delivery=_dt(8, 18),
        ))

    # ---- 新售后：换货 / 仅退款 / 已完成 / 已拒绝 ----
    # AS1004：换货，关联 ORD1001（U001，已发货）
    if (await session.get(AfterSale, "AS1004")) is None:
        session.add(AfterSale(
            after_sale_id="AS1004", order_id="ORD1001", user_id="U001", type="换货",
            reason="尺码偏大想换小一码", apply_time=_dt(2, 11),
            as_status="换货中", refund_amount=None, refund_progress="换货申请已通过，等待寄回",
        ))
    # AS1005：仅退款，关联 ORD1004（U002，待发货）——避免和 AS1002 同订单冲突
    if (await session.get(AfterSale, "AS1005")) is None:
        session.add(AfterSale(
            after_sale_id="AS1005", order_id="ORD1004", user_id="U002", type="仅退款",
            reason="未发货仅退款", apply_time=_dt(3, 10),
            as_status="退款中", refund_amount=999.00, refund_progress="仅退款审核通过，退款处理中",
        ))
    # AS1006：退货退款（已完成），关联 ORD1006（U003，已发货）——避免和 AS1001 同订单
    if (await session.get(AfterSale, "AS1006")) is None:
        session.add(AfterSale(
            after_sale_id="AS1006", order_id="ORD1006", user_id="U003", type="退货退款",
            reason="不满意退货", apply_time=_dt(8, 10),
            as_status="已完成", refund_amount=899.00, refund_progress="已退款完成",
        ))
    # AS1007：换货（已拒绝），关联 ORD1004（U002）——但 ORD1004 已有 AS1005，避免同订单重复
    if (await session.get(AfterSale, "AS1007")) is None:
        session.add(AfterSale(
            after_sale_id="AS1007", order_id="ORD1003", user_id="U002", type="换货",
            reason="颜色不喜欢", apply_time=_dt(1, 10),
            as_status="已拒绝", refund_amount=None, refund_progress="换货申请已拒绝（超过换货期）",
        ))

    await session.flush()


def main() -> None:
    asyncio.run(seed())


if __name__ == "__main__":
    main()