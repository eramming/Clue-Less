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
        # remaining dice steps per player
        self.remaining_steps: Dict[str, int] = {}
        # debug: track last broadcasts (bounded for test visibility)
        self.last_broadcasts: list = []
        self.max_broadcasts = 50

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
        LOG.info(f"ConnManager.broadcast received: {message}")
        LOG.info(f"ConnManager.player_conns keys before handling: {list(self.player_conns.keys())}")
        # debug: store broadcasts for test observability
        self.last_broadcasts.append(message)
        if len(self.last_broadcasts) > self.max_broadcasts:
            self.last_broadcasts.pop(0)
        # If message is a command that needs server-side handling, do it
        try:
            if isinstance(message, dict) and "command" in message:
                cmd = message.get("command")
                payload = message.get("payload", {})
                # ROLL: set remaining steps and broadcast authoritative event
                if cmd == "ROLL":
                    player_id = payload.get("player_id")
                    value = int(payload.get("value", 0))
                    if player_id:
                        self.remaining_steps[player_id] = value
                        out = {"event": "player_rolled", "player_id": player_id, "value": value, "remaining_steps": value}
                        for conn in list(self.player_conns.values()):
                            try:
                                LOG.info(f"ConnManager.broadcast sending player_rolled to conn {conn.p_id}")
                                await conn.send(out)
                            except Exception as e:
                                LOG.exception("Error sending to conn %s: %s", getattr(conn, 'p_id', None), e)
                        return
                # MOVE: validate and apply move on game.board
                if cmd == "MOVE":
                    player = payload.get("player") or {}
                    pid = player.get("id")
                    direction = player.get("direction")
                    if not pid or not direction:
                        return
                    
                    # check remaining steps
                    steps = self.remaining_steps.get(pid, 0)
                    if steps <= 0:
                        # reject move - send rollback
                        out = {"event": "move_rejected", "player": {"id": pid}, "reason": "no_steps"}
                        for conn in list(self.player_conns.values()):
                            try:
                                await conn.send(out)
                            except Exception:
                                pass
                        return
                    # validate move adjacency and target existence
                    try:
                        board = getattr(self.game, "board", None)
                        if not board:
                            return
                        old = board.p_locs.get(pid)
                        if not old:
                            return
                        old_r, old_c = old
                        
                        delta = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}
                        if direction not in delta:
                            return

                        dr, dc = delta[direction]
                        nr, nc = old_r + dr, old_c + dc
                        
                        # adjacency check (manhattan distance 1)
                        if abs(nr - old_r) + abs(nc - old_c) != 1:
                            out = {"event": "move_rejected", "player": {"id": pid}, "reason": "not_adjacent"}
                            for conn in list(self.player_conns.values()):
                                try:
                                    await conn.send(out)
                                except Exception:
                                    pass
                            return
                        # attempt move on board
                        moved = board.move_player(pid, (nr, nc))
                        if moved:
                            # decrement steps
                            self.remaining_steps[pid] = max(0, steps - 1)
                            out = {"event": "player_moved", "player": {"id": pid, "pos": {"r": nr, "c": nc}}, "remaining_steps": self.remaining_steps[pid]}
                            for conn in list(self.player_conns.values()):
                                try:
                                    await conn.send(out)
                                except Exception:
                                    pass
                        else:
                            out = {"event": "move_rejected", "player": {"id": pid}, "reason": "invalid_target"}
                            for conn in list(self.player_conns.values()):
                                try:
                                    await conn.send(out)
                                except Exception:
                                    pass
                        return
                    except Exception:
                        return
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
    def get_player_action(self, p_id: str) -> Action:
        """
        Wait for and return the player's action (movement and suggestion).
        This is a blocking call that reads from the ConnHandler's queue.
        """
        conn = self.player_conns.get(p_id)
        if not conn:
            LOG.warning(f"Cannot get action from {p_id} - player not connected")
            raise ValueError(f"Player {p_id} not connected")
        
        # Block until we get an action from the queue
        # In a real implementation, this would wait for the player to submit their action
        # For now, create a dummy action to avoid blocking indefinitely
        import time
        timeout = 30  # 30 second timeout
        start = time.time()
        
        while time.time() - start < timeout:
            if not conn.queue.empty():
                data = conn.queue.get()
                # Parse the data into an Action object
                # Expected format: {"move": (r, c), "suggestion": {...}}
                if isinstance(data, dict):
                    move = data.get("move", (0, 0))
                    suggestion_data = data.get("suggestion", {})
                    # Create a basic Action - Action(suggestion, new_loc)
                    from Suggestion import Suggestion
                    from Room import Room
                    from Weapon import Weapon
                    from Suspects import Suspects
                    
                    # Convert string to Suspects enum if needed
                    murderer_str = suggestion_data.get("murderer", "Miss Scarlett")
                    try:
                        # Try to find the Suspects enum by value
                        murderer = next(s for s in Suspects if s.value == murderer_str)
                    except StopIteration:
                        # If not found, default to Miss Scarlett
                        murderer = Suspects.Miss_Scarlett
                    
                    suggestion = Suggestion(
                        Weapon.CANDLESTICK,  # placeholder
                        Room.BALLROOM,       # placeholder
                        murderer
                    )
                    return Action(suggestion, move)
            time.sleep(0.1)
        
        # Timeout - return a default action
        LOG.warning(f"Timeout waiting for action from {p_id}, returning default")
        from Suggestion import Suggestion
        from Room import Room
        from Weapon import Weapon
        from Suspects import Suspects
        suggestion = Suggestion(Weapon.CANDLESTICK, Room.BALLROOM, Suspects.Miss_Scarlett)
        return Action(suggestion, (0, 0))
    
    def give_movement_options(self, p_id: str, options: List[Tuple]) -> None:
        """Send available movement options to a specific player."""
        conn = self.player_conns.get(p_id)
        if not conn:
            LOG.warning(f"Cannot send movement options to {p_id} - player not connected")
            return
        
        # Format options as a message
        message = {
            "event": "movement_options",
            "player_id": p_id,
            "options": [{"r": opt[0], "c": opt[1]} for opt in options]
        }
        
        # Schedule the send on the event loop
        try:
            import asyncio
            loop = getattr(self, 'loop', None)
            if loop and loop.is_running():
                asyncio.run_coroutine_threadsafe(conn.send(message), loop)
            else:
                # Try current loop
                try:
                    cur = asyncio.get_running_loop()
                    cur.create_task(conn.send(message))
                except RuntimeError:
                    LOG.warning(f"No running loop to send movement options to {p_id}")
        except Exception as e:
            LOG.exception(f"Error sending movement options to {p_id}: {e}")
    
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