from fastapi import APIRouter, Depends

from app.api.deps import get_current_agent
from app.observability.langfuse import get_langfuse_base_url

router = APIRouter(prefix="/api/agent/dashboard", tags=["dashboard"])


@router.get("/overview")
async def overview(_: str = Depends(get_current_agent)):
    return {
        "mode": "langfuse_ui",
        "langfuse_url": get_langfuse_base_url(),
        "message": "V1 概览指标通过 Langfuse Cloud UI 查看",
    }


@router.get("/tools")
async def tools(_: str = Depends(get_current_agent)):
    return {"langfuse_url": get_langfuse_base_url(), "message": "请在 Langfuse UI 查看工具调用明细"}


@router.get("/retrieval")
async def retrieval(_: str = Depends(get_current_agent)):
    return {"langfuse_url": get_langfuse_base_url(), "message": "请在 Langfuse UI 查看检索明细"}


@router.get("/traces")
async def traces(_: str = Depends(get_current_agent)):
    return {"langfuse_url": get_langfuse_base_url(), "message": "请在 Langfuse UI 查看会话链路"}


@router.get("/trace/{conversation_id}")
async def trace(conversation_id: str, _: str = Depends(get_current_agent)):
    return {
        "langfuse_url": get_langfuse_base_url(),
        "session_id": conversation_id,
        "message": "请在 Langfuse UI 按 session_id 筛选会话链路",
    }