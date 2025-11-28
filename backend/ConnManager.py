from fastapi import WebSocket
from ConnHandler import ConnHandler
from Suggestion import Suggestion
from GameState import GameState
from typing import List, Tuple, Dict
from collections.abc import Callable
from Player import Player
from logging import getLogger

LOG = getLogger(__name__)


class ConnManager:

    def __init__(self, get_game_state: Callable[[None], GameState]) -> None:
        self.player_conns: Dict[str, ConnHandler] = {}
        self.generate_game_state: Callable[[None], GameState] = get_game_state
    
    def get_by_id(self, id: str) -> ConnHandler:
        return self.player_conns[id]

    def connect_player(self, p_id: str, websocket: WebSocket) -> None:
        self.player_conns[p_id] = ConnHandler(p_id, websocket, self.disconnect_player, manager=self)

    async def disconnect_player(self, player_id: str) -> None:
        LOG.debug(f"Disconnecting {player_id}")
        self.player_conns.pop(player_id, None)
        await self.broadcast({
            "event": "game_notification",
            "message": f"👋 A player left the game.",
            "type": "player_left"
        })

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

    async def broadcast_end_game(self, pname: str, soln: Suggestion) -> None:
        (s, r, w) = soln.as_tuple()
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

    async def broadcast_new_turn(self, player_up: Player, players: List[Player]) -> None:
        order = [{"id": p.id, "name": p.name} for p in players]
        await self.broadcast({"event": "turn_update", "current_turn_id": player_up.id, "order": order})
        await self.broadcast({
            "event": "game_notification",
            "message": f"🎯 It's {player_up.name}'s turn",
            "type": "turn_change"
        })

    async def broadcast_suggestion(self, p_name: str, sug: Suggestion) -> None:
        await self.broadcast({
            "event": "game_notification",
            "message": f"🔍 {p_name} suggests: {sug.suspect.value} in the {sug.room.value} with the {sug.weapon.value}",
            "type": "suggestion",
            "player_name": p_name,
            "suggestion": {
                "suspect": sug.suspect.value,
                "room": sug.room.value,
                "weapon": sug.weapon.value
            }
        })
    
    async def broadcast_disproved(self, disprover_name: str) -> None:
        await self.broadcast({
            "event": "game_notification",
            "message": f"❌ {disprover_name} disproved the suggestion",
            "type": "disprove",
            "disprover_name": disprover_name
        })
        

    async def broadcast_not_disproved(self) -> None:
        await self.broadcast({
            "event": "game_notification",
            "message": f"✅ No one could disprove the suggestion!",
            "type": "no_disprove"
        })

    async def broadcast(self, message: dict) -> None:
        for conn in self.player_conns.values():
            await conn.send(message)
    
    # ----------Multicast----------

    
    # ----------Unicast----------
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

    async def send_disproved_privately(self, suggester_id: str, card_type: str,
                                       card_value: str, disprover_name: str) -> None:
        message = {
            "event": "disprove_private",
            "disprover_name": disprover_name,
            "card_type": card_type,
            "card_value": card_value
        }
        await self.send_private_message(suggester_id, message)


    async def send_private_message(self, player_id: str, message: dict):
        """Send a private message to a single player (safe for both sync and async contexts)."""
        conn = self.player_conns[player_id]
        if not conn:
            LOG.warning(f"Cannot send private message — player {player_id} not connected.")
            return
        await conn.send(message)
