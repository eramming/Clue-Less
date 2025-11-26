from Action import Action
from fastapi import WebSocket
from ConnHandler import ConnHandler
from Suggestion import Suggestion
from GameState import GameState
from typing import List, Tuple, Union, Dict
from Room import Room
from Weapon import Weapon
from collections.abc import Callable
from Player import Player
from logging import getLogger

LOG = getLogger(__name__)


class ConnManager:

    def __init__(self, get_game_state: Callable[[None], GameState]) -> None:
        self.player_conns: Dict[str, ConnHandler] = {}
        self.generate_game_state: Callable[[None], GameState] = get_game_state

    # TODO: Returns the number of players in the lobby that are ready to start
    def num_ready(self) -> int:
        raise NotImplementedError()
    
    def get_by_id(self, id: str) -> ConnHandler:
        return self.player_conns[id]

    def connect_player(self, p_id: str, websocket: WebSocket) -> None:
        self.player_conns[p_id] = ConnHandler(p_id, websocket, self.disconnect_player, manager=self)

    def disconnect_player(self, player_id: str) -> None:
        # COMMENTED CODE BELOW WAS COPIED FROM ANOTHER FILE.
        # IT IS WRONG IN SO MANY WAYS, BUT MAY OFFER A GOOD REMINDER
        # OF THINGS THAT NEED TO BE DONE IN THIS FUNCTION

        # self.game.remove_player(self.p_id)
        # # Also remove from any room/passages occupancy if present
        # try:
        #     grid = self.game.board.board
        #     for r in range(getattr(self.game.board, 'board_height', 0)):
        #         for c in range(getattr(self.game.board, 'board_width', 0)):
        #             space = grid[r, c]
        #             # Passageway has single player attr
        #             if hasattr(space, 'player') and getattr(space, 'player') is not None and getattr(space.player, 'id', None) == self.p_id:
        #                 space.player = None
        #             # RoomSpace holds list of players
        #             if hasattr(space, 'players') and isinstance(space.players, list):
        #                 space.players = [p for p in space.players if getattr(p, 'id', None) != self.p_id]
        # except Exception:
        #     pass
        # # Adjust current turn index if necessary
        # try:
        #     if self.game.players:
        #         # If turn belonged to disconnected player, advance to next
        #         cur_id = getattr(self.game, 'get_current_turn_id', lambda: None)()
        #         if cur_id is None or all(p.id != cur_id for p in self.game.players):
        #             self.game.increment_turn()
        # except Exception:
        #     pass
        # except Exception as e:
        #     LOG.error(f"Failed internal cleanup after disconnect: {e}")
        # await self.game.broadcast_game_state()
        # await self.game.conn_manager.broadcast({
        #     "event": "game_notification",
        #     "message": f"👋 A player left the game.",
        #     "type": "player_left"
        # })

        # TODO: add logic to display notice to disonnected player, if forced
        LOG.debug(f"Disconnecting {player_id}")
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


    async def send_hand_privately(self, p: Player, solution: Suggestion):
            card_names = [c.value for c in p.cards]
            # Include solution for debugging in frontend console
            message = {
                "type": "PLAYER_HAND",
                "hand": card_names,
                "solution": {
                    "room": solution.room.value,
                    "weapon": solution.weapon.value,
                    "suspect": solution.suspect.value
                }
            }
            await self.send_private_message(p.id, message)
            LOG.info(f"Sent hand to {p.name}: {card_names}")

    # -----------Broadcast--------------
    async def broadcast_new_player(self, p: Player) -> None:
        await self.broadcast_game_state()
        await self.broadcast({
            "event": "game_notification",
            "message": f"👋 {p.name} joined the game",
            "type": "player_join",
            "player_name": p.name
        })

    async def broadcast_movement(self, p: Player, target_pos: Tuple) -> None:
        await self.broadcast_game_state()
        await self.broadcast({
            "event": "game_notification",
            "message": f"🚶 {p.name} moved to position ({target_pos[0]}, {target_pos[1]})",
            "type": "move",
            "player_id": p.id,
            "player_name": p.name,
            "position": {"r": int(target_pos[0]), "c": int(target_pos[1])}
        })

    async def broadcast_game_state(self) -> None:
        gs: GameState = self.generate_game_state()
        player_states = [{"id": ps.p_id, "name": ps.p_name, "pos": {"r": ps.r_loc, "c": ps.c_loc}}\
                         for ps in gs.player_states]
        update_message = {
            "event": "game_state_update",
            "game_state": {
                "players": player_states,
                "current_turn_id": gs.turn_indx
            }
        }
        await self.broadcast(update_message)

    async def broadcast_accusation(self, pname: str, accusation: Suggestion) -> None:
        (s, w, r) = accusation.as_tuple() 
        accusation_msg = f"⚖️ {pname} accuses: {s} with the {w} in the {r}"
        await self.broadcast({
            "event": "game_notification",
            "message": accusation_msg,
            "type": "accusation",
            "player_name": pname
        })

    async def broadcast_winner(self, pname: str, accusation: Suggestion) -> None:
        await self.broadcast_accusation(pname, accusation)
        (s, w, r) = accusation.as_tuple()
        await self.broadcast({
            "event": "game_notification",
            "message": f"🏆 {pname} made a correct accusation and wins!",
            "type": "win",
            "winner": pname,
            "solution": {"room": r, "weapon": w, "suspect": s}
        })

    async def end_game(self, pname: str, soln: Suggestion) -> None:
        (s, w, r) = soln.as_tuple()
        await self.broadcast({
            "event": "GAME_OVER",
            "winner": pname,
            "solution": {"room": r, "weapon": w, "suspect": s}
        })

    async def broadcast_wrong_accusation(self, pname: str, accusation: Suggestion) -> None:
        await self.broadcast_accusation(pname, accusation)
        (s, w, r) = accusation.as_tuple()
        await self.broadcast({
            "event": "game_notification",
            "message": f"❌ {pname}'s accusation was wrong. They are disqualified.",
            "type": "disqualified",
            "player_name": pname, 
            "accusation": {"room": r, "weapon": w, "suspect": s}
        })

    async def broadcast(self, message: dict) -> None:
        for conn in self.player_conns.values():
            await conn.send(message)
    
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

    async def send_private_message(self, player_id: str, message: dict):
        """Send a private message to a single player (safe for both sync and async contexts)."""
        conn = self.player_conns[player_id]
        if not conn:
            LOG.warning(f"Cannot send private message — player {player_id} not connected.")
            return
        await conn.send(message)
        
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