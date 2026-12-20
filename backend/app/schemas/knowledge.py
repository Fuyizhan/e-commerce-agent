from pydantic import BaseModel


class KnowledgeCreate(BaseModel):
    chunk_id: str
    content: str
    category: str
    related_sku: str | None = None
    source: str = ""