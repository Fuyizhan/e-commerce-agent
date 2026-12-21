from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.db.models import AfterSale, Conversation, Logistics, Order, Product, Ticket, User

_TABLE_CONFIG = {
    "user": {
        "model": User,
        "pk": "user_id",
        "fields": ["user_id", "nickname", "account", "password", "created_at"],
    },
    "product": {
        "model": Product,
        "pk": "sku_id",
        "fields": [
            "sku_id", "product_name", "brand", "colorway", "price", "stock",
            "size_list", "fit_desc", "tech_desc", "status",
        ],
    },
    "order": {
        "model": Order,
        "pk": "order_id",
        "fields": [
            "order_id", "user_id", "sku_id", "product_name", "size", "amount",
            "order_status", "create_time", "pay_time", "ship_time", "receiver_address",
        ],
    },
    "logistics": {
        "model": Logistics,
        "pk": "tracking_no",
        "fields": [
            "tracking_no", "order_id", "carrier", "logistics_status", "current_node",
            "trace", "estimated_delivery", "update_time",
        ],
    },
    "after_sale": {
        "model": AfterSale,
        "pk": "after_sale_id",
        "fields": [
            "after_sale_id", "order_id", "user_id", "type", "reason", "apply_time",
            "as_status", "refund_amount", "refund_progress", "update_time",
        ],
    },
}

_DATETIME_FIELDS = {
    "created_at", "create_time", "pay_time", "ship_time", "apply_time",
    "update_time", "estimated_delivery",
}


def _config(table: str) -> dict:
    if table not in _TABLE_CONFIG:
        raise ValueError("不支持的 Mock 表")
    return _TABLE_CONFIG[table]


def _coerce(field: str, value):
    if field in _DATETIME_FIELDS and isinstance(value, str) and value:
        return datetime.fromisoformat(value)
    return value


def _serialize(obj) -> dict:
    data = {}
    for col in obj.__table__.columns:
        value = getattr(obj, col.name)
        if isinstance(value, datetime):
            value = value.isoformat()
        elif isinstance(value, Decimal):
            value = float(value)
        data[col.name] = value
    return data


async def list_records(session: AsyncSession, table: str) -> list[dict]:
    cfg = _config(table)
    model = cfg["model"]
    result = await session.execute(select(model).order_by(getattr(model, cfg["pk"]).asc()))
    return [_serialize(obj) for obj in result.scalars().all()]


async def create_record(session: AsyncSession, table: str, data: dict) -> dict:
    cfg = _config(table)
    model = cfg["model"]
    pk = cfg["pk"]
    if not data.get(pk):
        raise ValueError(f"缺少主键 {pk}")
    values = {}
    for field in cfg["fields"]:
        if field in data and data[field] is not None:
            values[field] = _coerce(field, data[field])
    if table == "user" and values.get("password"):
        values["password"] = hash_password(values["password"])
    obj = model(**values)
    session.add(obj)
    await session.commit()
    await session.refresh(obj)
    return _serialize(obj)


async def update_record(session: AsyncSession, table: str, record_id: str, data: dict) -> dict | None:
    cfg = _config(table)
    model = cfg["model"]
    pk = cfg["pk"]
    obj = await session.get(model, record_id)
    if obj is None:
        return None
    for field in cfg["fields"]:
        if field == pk or field not in data:
            continue
        value = _coerce(field, data[field])
        if table == "user" and field == "password" and value:
            value = hash_password(value)
        setattr(obj, field, value)
    await session.commit()
    await session.refresh(obj)
    return _serialize(obj)


async def _has_references(session: AsyncSession, table: str, record_id: str) -> bool:
    checks = {
        "user": [
            (Order, Order.user_id),
            (Conversation, Conversation.user_id),
            (Ticket, Ticket.user_id),
            (AfterSale, AfterSale.user_id),
        ],
        "product": [(Order, Order.sku_id)],
        "order": [
            (Logistics, Logistics.order_id),
            (AfterSale, AfterSale.order_id),
            (Ticket, Ticket.order_id),
        ],
        "logistics": [],
        "after_sale": [],
    }
    for model, column in checks.get(table, []):
        count = await session.scalar(select(func.count()).select_from(model).where(column == record_id))
        if count:
            return True
    return False


async def delete_record(session: AsyncSession, table: str, record_id: str) -> tuple[str, str | None]:
    cfg = _config(table)
    model = cfg["model"]
    obj = await session.get(model, record_id)
    if obj is None:
        return "not_found", None
    if await _has_references(session, table, record_id):
        return "has_references", None
    await session.delete(obj)
    await session.commit()
    return "deleted", record_id