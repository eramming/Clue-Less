from fastapi import WebSocket, WebSocketDisconnect, WebSocketException
import asyncio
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


    async def open_conn(self) -> None:
        try:
            while True:
                data = await self.ws.receive_json()
                # queue raw message for potential internal consumption
                LOG.info(f"ConnHandler[{self.p_id}] received: {data}")
                self.queue.put(data)
                try:
                    # Pass to manager for server-side handling if available
                    if isinstance(data, dict) and ("command" in data or "event" in data):
                        if self.manager:
                            LOG.info(f"ConnHandler[{self.p_id}] scheduling manager.broadcast")
                            # We're already in an async context (open_conn is async), so use create_task
                            # This ensures the broadcast executes in the same event loop context as TestClient
                            asyncio.create_task(self.manager.broadcast(data))
                except Exception as e:
                    LOG.exception("Error passing message to manager: %s", e)
        except WebSocketDisconnect:
            self.on_disconnect(self.p_id)

    async def send(self, payload: dict) -> None:
        try:
            LOG.info(f"ConnHandler[{self.p_id}] sending payload: {payload}")
            await self.ws.send_json(payload)
        except WebSocketDisconnect:
            self.on_disconnect(self.p_id)

    async def close(self) -> None:
        try:
            await self.ws.close()
        except WebSocketException as e:
            LOG.error(f"WebSocket closed with exception: {e}")
    