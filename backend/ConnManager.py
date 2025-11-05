from email import message
from Action import Action
from fastapi import WebSocket
from ConnHandler import ConnHandler
from Suggestion import Suggestion
from typing import List, Tuple, Union, Dict
from Room import Room
from Weapon import Weapon
from Player import Player
from logging import getLogger

LOG = getLogger(__name__)


class ConnManager:

    def __init__(self) -> None:
        self.player_conns: Dict[str, ConnHandler] = {}
        # optional reference to owning game (set by game when created)
        self.game = None

    # TODO: Returns the number of players in the lobby that are ready to start
    def num_ready(self) -> int:
        raise NotImplementedError()
    
    def get_by_id(self, id: str) -> ConnHandler:
        return self.player_conns[id]

    def connect_player(self, p_id: str, websocket: WebSocket) -> None:
        # create handler and give it a reference to this manager
        conn = ConnHandler(p_id, websocket, self.disconnect_player, manager=self)
        # capture the running event loop (so threaded code can schedule coroutines)
        import asyncio
        try:
            self.loop = asyncio.get_running_loop()
            LOG.info(f"ConnManager.connect_player captured loop: {self.loop}")
        except RuntimeError:
            # not running in event loop
            self.loop = None
        # DO NOT start conn.open_conn() - main.py handles WebSocket receives
        # Starting it here causes "cannot call recv while another coroutine is already waiting"
        self.player_conns[p_id] = conn 


    def disconnect_player(self, player_id: str) -> None:
        # TODO: add logic to display notice to disonnected player, if forced
        LOG.info(f"ConnManager.disconnect_player called for {player_id}")
        conn = self.player_conns.pop(player_id, None)
        if not conn:
            return
        # Schedule the close coroutine on the captured loop to avoid "never awaited" warning
        try:
            import asyncio
            coro = conn.close()
            loop = getattr(self, 'loop', None)
            if loop and loop.is_running():
                try:
                    asyncio.run_coroutine_threadsafe(coro, loop)
                    LOG.info(f"Scheduled conn.close for {player_id} on loop")
                except Exception as e:
                    LOG.exception(f"Failed to schedule close for {player_id}: {e}")
            else:
                # If no captured loop, try to schedule on current event loop
                try:
                    cur = asyncio.get_running_loop()
                    cur.create_task(coro)
                    LOG.info(f"Scheduled conn.close for {player_id} on current loop")
                except RuntimeError:
                    LOG.warning(f"No running loop to schedule close for {player_id}")
        except Exception as e:
            LOG.exception(f"Exception scheduling close for {player_id}: {e}")

    # -----------Broadcast--------------
    async def broadcast(self, message: dict):
        #LOG.info(f"ConnManager.broadcast received: {message}")
        #LOG.info(f"ConnManager.player_conns keys before handling: {list(self.player_conns.keys())}")
        # debug: store broadcasts for test observability
        # self.last_broadcasts.append(message)
        #if len(self.last_broadcasts) > self.max_broadcasts:
        #    self.last_broadcasts.pop(0)
        # If message is a command that needs server-side handling, do it
        try:
            if isinstance(message, dict) and "command" in message:
                cmd = message.get("command")
                payload = message.get("payload", {})
                # Handle other commands here if needed
                pass
        except Exception:
            pass

        # default: simple broadcast of provided message
        for conn in list(self.player_conns.values()):
            try:
                await conn.send(message)
            except Exception:
                pass
    
    # ----------Multicast----------
    def share_updates_with_others(self, originating_id: str, action: Action) -> None:
        payload: dict = action.__dict__
        for id, conn in list(self.player_conns.items()):
            if id != originating_id:
                # send is async on ConnHandler, schedule it
                try:
                    import asyncio
                    asyncio.create_task(conn.send(payload))
                except Exception:
                    pass

    
    # ----------Unicast----------
    # TODO: Returns the movement and suggestion of the player
    """
    def get_player_action(self, p_id: str) -> Action:
        raise NotImplementedError()
    """
    
    def give_movement_options(self, p_id: str, options: List[Tuple]) -> None:
        raise NotImplementedError()

    def send_private_message(self, player_id: str, message: dict):
        """Send a private message to a single player (safe for both sync and async contexts)."""
        conn = self.player_conns.get(player_id)
        if not conn:
            LOG.warning(f"Cannot send private message — player {player_id} not connected.")
            return

        import asyncio
        loop = getattr(self, 'loop', None)
        try:
            if loop and loop.is_running():
                asyncio.run_coroutine_threadsafe(conn.send(message), loop)
            else:
                asyncio.run(conn.send(message))
            LOG.info(f"📨 Sent private message to {player_id}: {message}")
        except Exception as e:
            LOG.exception(f"Failed to send private message to {player_id}: {e}")
        
    def send_evidence(self, p_id: str, ev: Union[Room, Weapon, Player, None]) -> None:
        raise NotImplementedError()
    
    def get_accusation(self, p_id: str) -> Suggestion:
        raise NotImplementedError()
    
    # Leave an active game.
    def quit(self, p_id: str) -> None:
        raise NotImplementedError()
    
    # Leave a party
    def leave_party(self, p_id: str) -> None:
        raise NotImplementedError()