import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import agent, chat
from app.config import get_settings
from app.services.timeout_service import run_timeout_loop

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(run_timeout_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.include_router(chat.router)
app.include_router(agent.router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": settings.app_name, "version": "0.1.0"}