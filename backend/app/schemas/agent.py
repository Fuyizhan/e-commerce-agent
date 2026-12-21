from pydantic import BaseModel


class AgentMessageRequest(BaseModel):
    content: str


class TicketStatusRequest(BaseModel):
    status: str