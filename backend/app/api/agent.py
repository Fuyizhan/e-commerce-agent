from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, verify_password
from app.rag import service as rag_service
from app.db import get_session
from app.db.models import Agent
from app.schemas.auth import LoginRequest, LoginResponse
from app.schemas.knowledge import KnowledgeCreate

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/login", response_model=LoginResponse)
async def agent_login(body: LoginRequest, session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Agent).where(Agent.account == body.account))
    agent = result.scalar_one_or_none()
    if agent is None or not verify_password(body.password, agent.password):
        raise HTTPException(status_code=401, detail="账号或密码错误")
    token = create_access_token(subject=agent.agent_id, role="agent")
    return LoginResponse(access_token=token)

@router.get("/knowledge")
def list_knowledge(limit: int = 100, offset: int = 0):
    return rag_service.list_chunks(limit=limit, offset=offset)


@router.post("/knowledge")
def create_knowledge(body: KnowledgeCreate):
    rag_service.create_chunk(
        chunk_id=body.chunk_id,
        content=body.content,
        category=body.category,
        related_sku=body.related_sku,
        source=body.source,
    )
    return {"chunk_id": body.chunk_id}


@router.put("/knowledge/{chunk_id}")
def update_knowledge(chunk_id: str, body: KnowledgeCreate):
    rag_service.delete_chunk(chunk_id)
    rag_service.create_chunk(
        chunk_id=chunk_id,
        content=body.content,
        category=body.category,
        related_sku=body.related_sku,
        source=body.source,
    )
    return {"chunk_id": chunk_id}


@router.delete("/knowledge/{chunk_id}")
def delete_knowledge(chunk_id: str):
    rag_service.delete_chunk(chunk_id)
    return {"chunk_id": chunk_id}