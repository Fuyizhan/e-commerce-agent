import enum


class ConversationStatus(str, enum.Enum):
    AI_ACTIVE = "AI_ACTIVE"
    WAITING_HUMAN = "WAITING_HUMAN"
    HUMAN_ACTIVE = "HUMAN_ACTIVE"
    ENDED = "ENDED"


class SenderType(str, enum.Enum):
    USER = "user"
    AGENT = "agent"
    HUMAN = "human"
    SYSTEM = "system"


class MessageType(str, enum.Enum):
    TEXT = "text"
    CARD = "card"
    SYSTEM = "system"


class TicketStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"


# 工单类型：与工具 create_ticket.type 白名单保持一致
TICKET_TYPES = [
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
    "漏发",
]

# 转人工原因：与工具 transfer_human.reason 白名单保持一致
TRANSFER_REASONS = [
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