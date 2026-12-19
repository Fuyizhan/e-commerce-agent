from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, verify_password
from app.db import get_session
from app.db.models import Agent
from app.schemas.auth import LoginRequest, LoginResponse

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/login", response_model=LoginResponse)
async def agent_login(body: LoginRequest, session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Agent).where(Agent.account == body.account))
    agent = result.scalar_one_or_none()
    if agent is None or not verify_password(body.password, agent.password):
        raise HTTPException(status_code=401, detail="账号或密码错误")
    token = create_access_token(subject=agent.agent_id, role="agent")
    return LoginResponse(access_token=token)