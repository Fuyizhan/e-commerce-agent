# SQLAlchemy 2.0 异步模型

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.enums import ConversationStatus, MessageType, SenderType, TicketStatus


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "user"

    user_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    nickname: Mapped[str] = mapped_column(String(64), nullable=False)
    account: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class Agent(Base):
    __tablename__ = "agent"

    agent_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    account: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="agent")


class Product(Base):
    __tablename__ = "product"

    sku_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    product_name: Mapped[str] = mapped_column(String(128), nullable=False)
    brand: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    colorway: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    size_list: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    fit_desc: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tech_desc: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="在售")


class Order(Base):
    __tablename__ = "order"

    order_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("user.user_id"), nullable=False, index=True)
    sku_id: Mapped[str] = mapped_column(ForeignKey("product.sku_id"), nullable=False)
    product_name: Mapped[str] = mapped_column(String(128), nullable=False)
    size: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    order_status: Mapped[str] = mapped_column(String(32), nullable=False)
    create_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    pay_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ship_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    receiver_address: Mapped[str] = mapped_column(String(256), nullable=False, default="")


class Logistics(Base):
    __tablename__ = "logistics"

    tracking_no: Mapped[str] = mapped_column(String(64), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.order_id"), unique=True, nullable=False, index=True)
    carrier: Mapped[str] = mapped_column(String(64), nullable=False)
    logistics_status: Mapped[str] = mapped_column(String(32), nullable=False)
    current_node: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    trace: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    estimated_delivery: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    update_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class AfterSale(Base):
    __tablename__ = "after_sale"

    after_sale_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("order.order_id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("user.user_id"), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    apply_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    as_status: Mapped[str] = mapped_column(String(32), nullable=False)
    refund_amount: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    refund_progress: Mapped[str] = mapped_column(Text, nullable=False, default="")
    update_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class Conversation(Base):
    __tablename__ = "conversation"

    conversation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("user.user_id"), unique=True, nullable=False, index=True)
    status: Mapped[ConversationStatus] = mapped_column(String(32), nullable=False, default=ConversationStatus.AI_ACTIVE.value)
    last_user_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_active_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    assigned_agent_id: Mapped[str | None] = mapped_column(ForeignKey("agent.agent_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class Message(Base):
    __tablename__ = "message"
    __table_args__ = (UniqueConstraint("conversation_id", "client_msg_id", name="uq_message_conversation_client_msg"),)

    message_id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversation.conversation_id"), nullable=False, index=True)
    sender_type: Mapped[SenderType] = mapped_column(String(16), nullable=False)
    sender_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    msg_type: Mapped[MessageType] = mapped_column(String(16), nullable=False, default=MessageType.TEXT.value)
    client_msg_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class Ticket(Base):
    __tablename__ = "ticket"

    ticket_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("user.user_id"), nullable=False, index=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversation.conversation_id"), nullable=False, index=True)
    order_id: Mapped[str | None] = mapped_column(ForeignKey("order.order_id"), nullable=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[TicketStatus] = mapped_column(String(16), nullable=False, default=TicketStatus.PENDING.value)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="agent")
    assigned_agent_id: Mapped[str | None] = mapped_column(ForeignKey("agent.agent_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)