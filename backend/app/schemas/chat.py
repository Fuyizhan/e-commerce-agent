from datetime import datetime

from pydantic import BaseModel


class MessageRequest(BaseModel):
    content: str
    client_msg_id: str
    case_id: str | None = None


class MessageOut(BaseModel):
    message_id: str
    sender_type: str
    sender_id: str | None = None
    content: str
    msg_type: str
    created_at: datetime


class ConversationStatusOut(BaseModel):
    conversation_id: str
    conversation_status: str
    assigned_agent_id: str | None = None