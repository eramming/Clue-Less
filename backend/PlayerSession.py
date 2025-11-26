from LiveClueGame import LiveClueGame
from fastapi import WebSocket, WebSocketDisconnect
from Weapon import Weapon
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
                msg = await self.ws.receive_json()
                command = msg.get("command")
                payload = msg.get("payload", {})
                LOG.info(f"Received {command} from player {self.p_id}")

                if command == "START":
                    await self.handle_start(self.game)
                elif command == "CHAT":
                    await self.handle_chat(payload, self.game, self.p_id)
                elif command == "SUGGEST":
                    await self.handle_suggest(self.game, self.p_id, self.ws, payload)
                elif command == "ACCUSE":
                    try:
                        if not self.game.is_players_turn(self.p_id):
                            self.send_error("accuse_error", "Not your turn")
                            continue
                        suspect = payload.get("suspect")
                        weapon = payload.get("weapon")
                        room = payload.get("room")
                        if not suspect or not weapon or not room:
                            self.send_error("accuse_error", "Missing suspect, weapon, or room")
                            continue

                        # Resolve player name
                        player_name = next((p.name for p in self.game.get_players() if p.id == self.p_id), "Player")

                        # Announce accusation
                        accusation_msg = f"⚖️ {player_name} accuses: {suspect} with the {weapon} in the {room}"
                        await self.game.conn_manager.broadcast({
                            "event": "game_notification",
                            "message": accusation_msg,
                            "type": "accusation",
                            "player_name": player_name
                        })

                        # Compare with solution
                        sol = getattr(self.game, 'solution', None)
                        if sol and sol.suspects.value == suspect and sol.weapon.value == weapon and sol.room.value == room:
                            # Correct accusation -> game over
                            # Set game over flag on game instance
                            try:
                                setattr(self.game, "is_over", True)
                            except Exception:
                                pass
                            payload = {
                                "event": "game_notification",
                                "message": f"🏆 {player_name} made a correct accusation and wins!",
                                "type": "win",
                                "winner": player_name,
                                "solution": {"room": sol.room.value, "weapon": sol.weapon.value, "suspect": sol.suspects.value}
                            }
                            await self.game.conn_manager.broadcast(payload)
                            # Dedicated GAME_OVER event for frontend modal handling
                            await self.game.conn_manager.broadcast({
                                "event": "GAME_OVER",
                                "winner": player_name,
                                "solution": {"room": sol.room.value, "weapon": sol.weapon.value, "suspect": sol.suspects.value}
                            })
                        else:
                            # Wrong accusation -> disqualify player and advance turn
                            # Mark disqualified on Player object if present
                            for p in self.game.get_players():
                                if p.id == self.p_id and hasattr(p, 'is_disqualified'):
                                    p.is_disqualified = True
                                    break
                            await self.game.conn_manager.broadcast({
                                "event": "game_notification",
                                "message": f"❌ {player_name}'s accusation was wrong. They are disqualified.",
                                "type": "disqualified",
                                "player_name": player_name
                            })
                            # Advance turn to next non-disqualified player
                            try:
                                self.game.increment_turn()
                                # Skip disqualified players
                                for _ in range(len(self.game.get_players())):
                                    cur_id = self.game.get_current_turn_id()
                                    cur_player = next((p for p in self.game.get_players() if p.id == cur_id), None)
                                    if cur_player and getattr(cur_player, 'is_disqualified', False):
                                        self.game.increment_turn()
                                    else:
                                        break
                                # Broadcast new turn
                                order = [{"id": p.id, "name": p.name} for p in self.game.get_players()]
                                current_id = self.game.get_current_turn_id()
                                await self.game.conn_manager.broadcast({"event": "turn_update", "current_turn_id": current_id, "order": order})
                            except Exception as e:
                                LOG.error(f"Failed to advance turn after wrong accusation: {e}")
                    except Exception as e:
                        LOG.error(f"ACCUSE handling failed: {e}")
                        await self.ws.send_json({"event": "accuse_error", "error": str(e)})
                elif command == "MOVE":
                    await self.handle_move(self.game, self.p_id, payload)
                elif command == "END_TURN":
                    # advance to next player's turn following join order
                    try:
                        # If game is over, ignore
                        if getattr(self.game, "is_over", False):
                            continue
                        players = self.game.get_players()
                        self.game.increment_turn()
                        turn_indx = self.game.turn_indx
                        order = [{"id": p.id, "name": p.name} for p in players]
                        current_id = players[turn_indx].id
                        payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
                        await self.game.conn_manager.broadcast(payload)
                    except Exception as e:
                        LOG.error(f"END_TURN handling failed: {e}")

        except WebSocketDisconnect:
            LOG.info(f"Player {self.p_id} disconnected")
            self.game.conn_manager.disconnect_player(self.p_id)
            # Broadcast updated players list and a leave notification
            try:
                # Remove player object from game players list and board tracking
                try:
                    self.game.remove_player(self.p_id)
                    # Also remove from any room/passages occupancy if present
                    try:
                        grid = self.game.board.board
                        for r in range(getattr(self.game.board, 'board_height', 0)):
                            for c in range(getattr(self.game.board, 'board_width', 0)):
                                space = grid[r, c]
                                # Passageway has single player attr
                                if hasattr(space, 'player') and getattr(space, 'player') is not None and getattr(space.player, 'id', None) == self.p_id:
                                    space.player = None
                                # RoomSpace holds list of players
                                if hasattr(space, 'players') and isinstance(space.players, list):
                                    space.players = [p for p in space.players if getattr(p, 'id', None) != self.p_id]
                    except Exception:
                        pass
                    # Adjust current turn index if necessary
                    try:
                        if self.game.players:
                            # If turn belonged to disconnected player, advance to next
                            cur_id = getattr(self.game, 'get_current_turn_id', lambda: None)()
                            if cur_id is None or all(p.id != cur_id for p in self.game.players):
                                self.game.increment_turn()
                    except Exception:
                        pass
                except Exception as e:
                    LOG.error(f"Failed internal cleanup after disconnect: {e}")
                await self.game.broadcast_game_state()
                await self.game.conn_manager.broadcast({
                    "event": "game_notification",
                    "message": f"👋 A player left the game.",
                    "type": "player_left"
                })
            except Exception as e:
                LOG.error(f"Failed to broadcast on disconnect: {e}")
        except Exception as e:
            LOG.error(f"Error in WebSocket for {self.p_id}: {e}")
            self.game.conn_manager.disconnect_player(self.p_id)

    
    async def handle_start(self, game: LiveClueGame) -> None:
        await game.conn_manager.broadcast({"type": "GAME_STARTED"})
        await game.conn_manager.broadcast({
            "event": "game_notification",
            "message": "🎮 Game started! First player's turn begins.",
            "type": "game_start"
        })
        # Initialize turn pointer and notify all clients
        try:
            starter = game.get_players()[0]
            order = [{"id": p.id, "name": p.name} for p in game.get_players()]
            payload = {"event": "turn_update", "current_turn_id": starter.id, "order": order}
            await game.conn_manager.broadcast(payload)
            await game.conn_manager.broadcast({
                "event": "game_notification",
                "message": f"🎯 It's {starter.name}'s turn",
                "type": "turn_start"
            })
        except Exception as e:
            LOG.error(f"Failed to broadcast initial turn: {e}")

    async def handle_chat(self, payload: dict, game: LiveClueGame, player_id: str) -> None:
        text = payload.get("text", "")
        await game.conn_manager.broadcast({
            "type": "CHAT",
            "player": player_id,
            "text": text
        })

    async def send_error(self, event: str, error: str, websocket: WebSocket) -> None:
        await websocket.send_json({"event": event, "error": error})

    async def disprove_suggestion(self, result: dict, websocket: WebSocket, game: LiveClueGame) -> None:
        disprove = result.get("disprove", {})
        if disprove.get("disproved"):
            await websocket.send_json({
                "event": "disprove_private",
                "disprover_name": disprove["disprover_name"],
                "card_type": disprove["card_type"],
                "card_value": disprove["card_value"]
            })
            await game.conn_manager.broadcast({
                "event": "game_notification",
                "message": f"❌ {disprove['disprover_name']} disproved the suggestion",
                "type": "disprove",
                "disprover_name": disprove["disprover_name"]
            })
        else:
            await game.conn_manager.broadcast({
                "event": "game_notification",
                "message": f"✅ No one could disprove the suggestion!",
                "type": "no_disprove"
            })

    async def make_suggestion(self, game: LiveClueGame, player_id: str, s: str, w: str) -> dict:
        result = game.make_suggestion(player_id, Suspect(s), Weapon(w))
        if "error" in result:
            self.send_error("suggest_error", result["error"])
            return
        p_name = game.get_player_name(player_id)
        await game.conn_manager.broadcast({
            "event": "game_notification",
            "message": f"🔍 {p_name} suggests: {result['suggestion']['suspect']} in the {result['suggestion']['room']} with the {result['suggestion']['weapon']}",
            "type": "suggestion",
            "player_name": p_name,
            "suggestion": result["suggestion"]
        })
        
        # If suspect was moved, broadcast that
        if result.get("suspect_moved"):
            await game.conn_manager.broadcast({
                "event": "game_notification",
                "message": f"👤 {result['suspect_player_name']} was moved to the {result['suggestion']['room']}",
                "type": "suspect_moved"
            })
            await game.broadcast_game_state()
        return result

    async def handle_suggest(self, game: LiveClueGame, player_id: str, websocket: WebSocket,
                            payload: dict) -> None:
        if not game.is_players_turn(player_id):
            self.send_error("suggest_error", "Not your turn")
            return
        suspect_value = payload.get("suspect")
        weapon_value = payload.get("weapon")
        if (not suspect_value or not weapon_value
            or not any(suspect_value == s.value for s in Suspect)
            or not any(weapon_value == w.value for w in Weapon)):
            self.send_error("suggest_error", "Invalid or missing suspect or weapon")
            return
        result = await self.make_suggestion(game, player_id, suspect_value, weapon_value)
        await self.disprove_suggestion(result, websocket, game)
        await self.advance_turn(game)
        LOG.info(f"Suggestion processed for {game.get_player_name(player_id)}")



    async def advance_turn(self, game: LiveClueGame) -> None:
        players = game.get_players()
        game.increment_turn()
        turn_indx = game.turn_indx
        order = [{"id": p.id, "name": p.name} for p in players]
        current_id = players[turn_indx].id
        next_player_name = players[turn_indx].name
        turn_payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
        await game.conn_manager.broadcast(turn_payload)
        await game.conn_manager.broadcast({
            "event": "game_notification",
            "message": f"🎯 It's {next_player_name}'s turn",
            "type": "turn_change"
        })
        LOG.info(f"Turn advanced to {current_id}")

    async def handle_move(self, game: LiveClueGame, player_id: str, payload: dict) -> None:
        if not game.is_players_turn(player_id):
            self.send_error("move_error", f"Not your turn. Turn: {game.get_current_turn_id()}")
            return
        target_r = payload.get("r")
        target_c = payload.get("c")
        if target_r is None or target_c is None:
            self.send_error("move_error", "Missing target coordinates")
            return
        target_pos = (int(target_r), int(target_c))
        
        was_moved: bool = await game.move_player(player_id, target_pos)
        if not was_moved:
            self.send_error("move_error", "Invalid move.")