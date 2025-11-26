from LiveClueGame import LiveClueGame
from fastapi import WebSocket, WebSocketDisconnect
from Suggestion import Suggestion
from Weapon import Weapon
from Room import Room
from Suspect import Suspect
from logging import Logger, getLogger

LOG: Logger = getLogger(__name__)


class PlayerSession:

    def __init__(self, game: LiveClueGame, p_id: str, ws: WebSocket) -> None:
        self.game: LiveClueGame = game
        self.p_id: str = p_id
        self.ws: WebSocket = ws


    async def run(self) -> None:
        try:
            while True:
                data: dict = await self.ws.receive_json()
                await self.handle_message(data)
        except WebSocketDisconnect:
            LOG.warning(f"Websocket disconnect. {self.p_id} left game {self.game.game_id}.")
            self.game.remove_player(self.p_id)


    async def handle_message(self, data: dict) -> None:
        command = data.get("command")
        payload = data.get("payload", {})
        LOG.info(f"Received {command} from player {self.p_id}")
        
        if command == "CHAT":
            await self.handle_chat(payload)
        elif not self.game.is_players_turn(self.p_id):
            self.send_error("turn_error", f"Not your turn. Turn: {self.game.get_current_turn_id()}")
        elif command == "START":
            await self.handle_start()
        elif command == "SUGGEST":
            await self.handle_suggest(payload)
        elif command == "ACCUSE":
            await self.handle_accuse()
        elif command == "MOVE":
            await self.handle_move(payload)
        elif command == "END_TURN":
            await self.handle_end_turn()

    
    async def handle_start(self) -> None:
        await self.game.conn_manager.broadcast({"type": "GAME_STARTED"})
        await self.game.conn_manager.broadcast({
            "event": "game_notification",
            "message": "🎮 Game started! First player's turn begins.",
            "type": "game_start"
        })
        starter = self.game.get_players()[0]
        order = [{"id": p.id, "name": p.name} for p in self.game.get_players()]
        payload = {"event": "turn_update", "current_turn_id": starter.id, "order": order}
        await self.game.conn_manager.broadcast(payload)
        await self.game.conn_manager.broadcast({
            "event": "game_notification",
            "message": f"🎯 It's {starter.name}'s turn",
            "type": "turn_start"
        })


    async def handle_chat(self, payload: dict) -> None:
        text = payload.get("text", "")
        await self.game.conn_manager.broadcast({
            "type": "CHAT",
            "player": self.p_id,
            "text": text
        })


    async def send_error(self, event: str, error: str) -> None:
        await self.ws.send_json({"event": event, "error": error})


    async def disprove_suggestion(self, result: dict) -> None:
        disprove = result.get("disprove", {})
        if disprove.get("disproved"):
            await self.ws.send_json({
                "event": "disprove_private",
                "disprover_name": disprove["disprover_name"],
                "card_type": disprove["card_type"],
                "card_value": disprove["card_value"]
            })
            await self.game.conn_manager.broadcast({
                "event": "game_notification",
                "message": f"❌ {disprove['disprover_name']} disproved the suggestion",
                "type": "disprove",
                "disprover_name": disprove["disprover_name"]
            })
        else:
            await self.game.conn_manager.broadcast({
                "event": "game_notification",
                "message": f"✅ No one could disprove the suggestion!",
                "type": "no_disprove"
            })


    async def make_suggestion(self, s: str, w: str) -> dict:
        result = self.game.make_suggestion(self.p_id, Suspect(s), Weapon(w))
        if "error" in result:
            self.send_error("suggest_error", result["error"])
            return
        p_name = self.game.get_player_name(self.p_id)
        await self.game.conn_manager.broadcast({
            "event": "game_notification",
            "message": f"🔍 {p_name} suggests: {result['suggestion']['suspect']} in the {result['suggestion']['room']} with the {result['suggestion']['weapon']}",
            "type": "suggestion",
            "player_name": p_name,
            "suggestion": result["suggestion"]
        })
        
        # If suspect was moved, broadcast that
        if result.get("suspect_moved"):
            await self.game.conn_manager.broadcast({
                "event": "game_notification",
                "message": f"👤 {result['suspect_player_name']} was moved to the {result['suggestion']['room']}",
                "type": "suspect_moved"
            })
            await self.game.broadcast_game_state()
        return result


    async def handle_suggest(self, payload: dict) -> None:
        suspect_value = payload.get("suspect")
        weapon_value = payload.get("weapon")
        if (not suspect_value or not weapon_value
            or not any(suspect_value == s.value for s in Suspect)
            or not any(weapon_value == w.value for w in Weapon)):
            self.send_error("suggest_error", "Invalid or missing suspect or weapon")
            return
        result = await self.make_suggestion(suspect_value, weapon_value)
        await self.disprove_suggestion(result)
        await self.advance_turn()
        LOG.info(f"Suggestion processed for {self.game.get_player_name(self.p_id)}")


    async def advance_turn(self) -> None:
        players = self.game.get_players()
        self.game.increment_turn()
        turn_indx = self.game.turn_indx
        order = [{"id": p.id, "name": p.name} for p in players]
        current_id = players[turn_indx].id
        next_player_name = players[turn_indx].name
        turn_payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
        await self.game.conn_manager.broadcast(turn_payload)
        await self.game.conn_manager.broadcast({
            "event": "game_notification",
            "message": f"🎯 It's {next_player_name}'s turn",
            "type": "turn_change"
        })
        LOG.info(f"Turn advanced to {current_id}")


    async def handle_accuse(self, payload: dict) -> None:
        suspect = payload.get("suspect")
        weapon = payload.get("weapon")
        room = payload.get("room")
        if not suspect or not weapon or not room:
            self.send_error("accuse_error", "Missing suspect, weapon, or room")
            return
        self.game.handle_accuse(Suggestion(Weapon(weapon), Room(room), Suspect(suspect)))


    async def handle_move(self, payload: dict) -> None:
        target_r = payload.get("r")
        target_c = payload.get("c")
        if target_r is None or target_c is None:
            self.send_error("move_error", "Missing target coordinates")
            return
        target_pos = (int(target_r), int(target_c))
        
        was_moved: bool = await self.game.move_player(self.p_id, target_pos)
        if not was_moved:
            self.send_error("move_error", "Invalid move.")

    async def handle_end_turn(self) -> None:
        players = self.game.get_players()
        self.game.increment_turn()
        turn_indx = self.game.turn_indx
        order = [{"id": p.id, "name": p.name} for p in players]
        current_id = players[turn_indx].id
        payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
        await self.game.conn_manager.broadcast(payload)