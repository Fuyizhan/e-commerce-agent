import jwt
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.security import decode_access_token
from app.ws.manager import manager

router = APIRouter()


def _payload(token: str) -> dict | None:
    try:
        return decode_access_token(token)
    except jwt.PyJWTError:
        return None


@router.websocket("/ws/chat")
async def chat_ws(websocket: WebSocket, token: str = Query(...)):
    payload = _payload(token)
    if payload is None or payload.get("role") != "consumer":
        await websocket.close(code=1008)
        return
    user_id = payload["sub"]
    await manager.connect_consumer(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect_consumer(user_id, websocket)


@router.websocket("/ws/agent")
async def agent_ws(websocket: WebSocket, token: str = Query(...)):
    payload = _payload(token)
    if payload is None or payload.get("role") != "agent":
        await websocket.close(code=1008)
        return
    await manager.connect_agent(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect_agent(websocket)