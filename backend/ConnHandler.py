from fastapi import WebSocket, WebSocketDisconnect
from queue import Queue
from collections.abc import Callable


class ConnHandler:

    def __init__(self, p_id: str, ws: WebSocket, on_disconnect: Callable[[str], None]):
        super().__init__()
        self.p_id: str = p_id
        self.ws: WebSocket = ws
        self.queue: Queue = Queue()
        self.on_disconnect: Callable[[str], None] = on_disconnect


    async def open_conn(self) -> None:
        try:
            while True:
                data = await self.ws.receive_json()
                self.queue.put(data)
        except WebSocketDisconnect:
            self.on_disconnect(self.p_id)

    async def send(self, payload: dict) -> None:
        try:
            await self.ws.send_json(payload)
        except WebSocketDisconnect:
            self.on_disconnect(self.p_id) 
    