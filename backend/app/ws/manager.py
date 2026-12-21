from collections import defaultdict

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self.agent_connections: set[WebSocket] = set()
        self.consumer_connections: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect_agent(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.agent_connections.add(websocket)

    def disconnect_agent(self, websocket: WebSocket) -> None:
        self.agent_connections.discard(websocket)

    async def connect_consumer(self, user_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self.consumer_connections[user_id].add(websocket)

    def disconnect_consumer(self, user_id: str, websocket: WebSocket) -> None:
        self.consumer_connections[user_id].discard(websocket)
        if not self.consumer_connections[user_id]:
            self.consumer_connections.pop(user_id, None)

    async def broadcast_agents(self, event: dict) -> None:
        stale: list[WebSocket] = []
        for ws in list(self.agent_connections):
            try:
                await ws.send_json(event)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect_agent(ws)

    async def send_consumer(self, user_id: str, event: dict) -> None:
        stale: list[WebSocket] = []
        for ws in list(self.consumer_connections.get(user_id, set())):
            try:
                await ws.send_json(event)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect_consumer(user_id, ws)


manager = ConnectionManager()