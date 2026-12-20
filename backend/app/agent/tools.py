from typing import Annotated, Literal, Optional

from langchain_core.tools import tool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AfterSale, Logistics, Order, Product
from app.rag import service as rag_service
from app.services import ticket_service, transfer_service


def _not_found(message: str = "未查询到相关记录") -> dict:
    return {"success": False, "reason": "NOT_FOUND", "message": message}


def build_tools(session: AsyncSession, user_id: str, conversation):
    @tool
    async def rag_search(
        query: Annotated[str, "一句完整、可独立成立的检索问题；把“这双”“它”等指代补全，不带入对话历史"],
        sku: Annotated[
            Optional[str],
            "商品SKU，如 SKU1001。问偏码/科技/适用场景时必传该商品的 sku；问售后政策时不传；上下文拿不到 SKU 时先向用户确认，不要猜",
        ] = None,
    ) -> dict:
        """回答需要解释、说明、建议类的问题，如“这鞋偏大吗”“适合什么打法”“怎么退货”“运费险怎么赔”“七天无理由怎么算”。

        只用于需要解释的开放式问题；价格、库存、尺码有无这类精确事实走 query_product。

        返回 data.answered 为 true 时，必须以 data.answer 为唯一事实来源，不得添加 answer 之外的事实；
        返回 data.answered 为 false 时，直接转述 data.answer 并询问用户是否需要转人工。
        """
        result = await rag_service.answer(query=query, sku=sku)
        return {"success": True, "data": result}

    @tool
    async def query_order(
        order_id: Annotated[str, "订单号，如 ORD1001"],
    ) -> dict:
        """按订单号查询订单信息：订单状态、商品、尺码、金额、下单时间。

        用户问“我的订单状态是什么”“订单多少钱”“买了什么”且有订单号时调用。
        查物流进度用 query_logistics，查售后进度用 query_after_sale，不要用本工具。
        """
        result = await session.execute(
            select(Order).where(Order.order_id == order_id, Order.user_id == user_id)
        )
        order = result.scalar_one_or_none()
        if order is None:
            return _not_found()
        return {
            "success": True,
            "data": {
                "order_id": order.order_id,
                "sku_id": order.sku_id,
                "product_name": order.product_name,
                "size": order.size,
                "amount": float(order.amount),
                "order_status": order.order_status,
                "create_time": order.create_time.isoformat() if order.create_time else None,
            },
        }

    @tool
    async def query_logistics(
        order_id: Annotated[str, "订单号，如 ORD1001"],
    ) -> dict:
        """按订单号查询物流进度：承运商、当前节点、轨迹、预计送达时间。

        用户问“快递到哪了”“怎么还没到”“物流进度”且有订单号时调用。
        查订单金额或商品明细用 query_order，不要用本工具。
        """
        result = await session.execute(
            select(Logistics)
            .join(Order, Logistics.order_id == Order.order_id)
            .where(Logistics.order_id == order_id, Order.user_id == user_id)
        )
        logistics = result.scalar_one_or_none()
        if logistics is None:
            return _not_found()
        return {
            "success": True,
            "data": {
                "tracking_no": logistics.tracking_no,
                "carrier": logistics.carrier,
                "logistics_status": logistics.logistics_status,
                "current_node": logistics.current_node,
                "trace": logistics.trace,
                "estimated_delivery": logistics.estimated_delivery.isoformat()
                if logistics.estimated_delivery
                else None,
            },
        }

    @tool
    async def query_product(
        sku: Annotated[str, "商品SKU，如 SKU1001；只接受 SKU，不接受商品名称"],
    ) -> dict:
        """按 SKU 查询商品的精确事实：名称、品牌、配色、价格、库存、可选尺码。

        用户问“多少钱”“还有货吗”“有42码吗”时调用。
        偏码、缓震科技、适用打法这类需要解释的问题走 rag_search，不要用本工具。
        用户已购买但不知道 SKU 时先用 list_user_orders 取；未购买且不知道 SKU 时先向用户确认型号，不要猜。
        """
        result = await session.execute(select(Product).where(Product.sku_id == sku))
        product = result.scalar_one_or_none()
        if product is None:
            return _not_found()
        return {
            "success": True,
            "data": {
                "sku_id": product.sku_id,
                "product_name": product.product_name,
                "brand": product.brand,
                "colorway": product.colorway,
                "price": float(product.price),
                "stock": product.stock,
                "size_list": product.size_list,
                "status": product.status,
            },
        }

    @tool
    async def query_after_sale(
        order_id: Annotated[str, "订单号，如 ORD1001"],
    ) -> dict:
        """按订单号查询已有售后单的进度：类型、状态、退款金额、进度说明。

        用户问“我的退货处理到哪了”“退款到账了吗”时调用。
        只查已有售后单；申请退货、换货、仅退款走 create_ticket，不要用本工具。
        """
        result = await session.execute(
            select(AfterSale).where(AfterSale.order_id == order_id, AfterSale.user_id == user_id)
        )
        records = list(result.scalars().all())
        data = [
            {
                "after_sale_id": r.after_sale_id,
                "type": r.type,
                "as_status": r.as_status,
                "refund_amount": float(r.refund_amount) if r.refund_amount is not None else None,
                "refund_progress": r.refund_progress,
                "apply_time": r.apply_time.isoformat() if r.apply_time else None,
            }
            for r in records
        ]
        return {"success": True, "data": {"after_sales": data}}

    @tool
    async def list_user_orders() -> dict:
        """列出当前登录用户的订单（订单号、SKU、商品名、尺码、状态、时间）。

        用户没给订单号或 SKU、需要先定位是哪个订单时调用；返回的 SKU 可直接用于 query_product。
        """
        result = await session.execute(
            select(Order).where(Order.user_id == user_id).order_by(Order.create_time.desc())
        )
        orders = list(result.scalars().all())
        data = [
            {
                "order_id": o.order_id,
                "sku_id": o.sku_id,
                "product_name": o.product_name,
                "size": o.size,
                "order_status": o.order_status,
                "create_time": o.create_time.isoformat() if o.create_time else None,
            }
            for o in orders
        ]
        return {"success": True, "data": {"orders": data, "total": len(data)}}


    @tool
    async def create_ticket(
        type:Literal[
        "催发货",
        "催物流",
        "修改收货地址",
        "修改订单信息",
        "取消订单",
        "退货",
        "换货",
        "仅退款",
        "质量问题",
        "少件",
        "错发",
        "漏发",],
        description: Annotated[str, "用户诉求的简要描述，含关键事实，如“下单3天未发货，要求今天发出”"],
        order_id: Annotated[Optional[str], "关联订单号，如 ORD1001；用户未提供时留空"] = None,
    ) -> dict:
        """当用户诉求需要后台人工处理时创建工单。

        普通写操作（催发货、催物流、改地址、改订单信息、取消订单、退货、换货、仅退款、质量问题、少件、错发、漏发）调用本工具，不要调 transfer_human。

        创建成功后向用户说明已受理并给出工单号；未创建成功前不要承诺处理时限。
        """
        return await ticket_service.create_or_reuse(
            session,
            user_id=user_id,
            conversation_id=conversation.conversation_id,
            ticket_type=type,
            description=description,
            order_id=order_id,
        )


    @tool(return_direct=True)
    async def transfer_human(
         reason: Literal[
        "button",
        "explicit_user_request",
        "complaint",
        "strong_emotion",
        "legal_safety",
        "privacy",
        "fraud",
        "payment_safety",
        "expedite_confirmed",
    ]
    ) -> dict:
        """当用户明确要求转人工、确认加急、投诉、情绪激烈，或涉及法律/人身安全/隐私/诈骗/支付安全时调用。

        调用成功后本轮终止，不再生成业务回复；普通写操作请走 create_ticket，不要用本工具。
        """
        return await transfer_service.transfer_to_human(
            session,
            user_id=user_id,
            conversation=conversation,
            reason=reason,
        )

    return [
        rag_search,
        query_order,
        query_logistics,
        query_product,
        query_after_sale,
        list_user_orders,
        create_ticket,
        transfer_human,
    ]