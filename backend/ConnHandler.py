from fastapi import WebSocket, WebSocketDisconnect, WebSocketException
from queue import Queue
from collections.abc import Callable
from logging import Logger, getLogger, INFO

LOG: Logger = getLogger(__name__)
LOG.setLevel(INFO)


class ConnHandler:

    def __init__(self, p_id: str, ws: WebSocket, on_disconnect: Callable[[str], None], manager=None):
        super().__init__()
        self.p_id: str = p_id
        self.ws: WebSocket = ws
        self.queue: Queue = Queue()
        self.on_disconnect: Callable[[str], None] = on_disconnect
        # optional reference to ConnManager for broadcasting
        self.manager = manager

    async def send(self, payload: dict) -> None:
        await self.ws.send_json(payload)

    async def close(self) -> None:
        try:
            await self.ws.close()
        except WebSocketException as e:
            LOG.error(f"WebSocket closed with exception: {e}")
    