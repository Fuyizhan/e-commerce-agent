import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import agent, chat, dashboard, mock as mock_api
from app.ws.routes import router as ws_router
from app.config import get_settings
from app.observability.trace_context import setup_logging
from app.services.timeout_service import run_timeout_loop

setup_logging()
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
app.include_router(mock_api.router)
app.include_router(dashboard.router)
app.include_router(ws_router)


