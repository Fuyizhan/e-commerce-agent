from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_agent
from app.db import get_session
from app.services import mock_service

router = APIRouter(prefix="/api/agent/mock", tags=["mock"])


@router.get("/{table}")
async def list_mock(
    table: str,
    _: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    try:
        return await mock_service.list_records(session, table)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{table}")
async def create_mock(
    table: str,
    body: dict,
    _: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    try:
        return await mock_service.create_record(session, table, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/{table}/{record_id}")
async def update_mock(
    table: str,
    record_id: str,
    body: dict,
    _: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    try:
        result = await mock_service.update_record(session, table, record_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="记录不存在")
    return result


@router.delete("/{table}/{record_id}")
async def delete_mock(
    table: str,
    record_id: str,
    _: str = Depends(get_current_agent),
    session: AsyncSession = Depends(get_session),
):
    try:
        status, deleted_id = await mock_service.delete_record(session, table, record_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if status == "not_found":
        raise HTTPException(status_code=404, detail="记录不存在")
    if status == "has_references":
        raise HTTPException(status_code=409, detail="存在关联数据，禁止删除")
    return {"deleted": deleted_id}