from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from AppManager import AppManager
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from GameState import GameState
from Player import Player
from logging import Logger, getLogger, INFO, basicConfig
import uuid, argparse, uvicorn
from Suspect import Suspect
from Weapon import Weapon
from LiveClueGame import LiveClueGame


basicConfig(
    level=INFO,  # root level
)
LOG: Logger = getLogger(__name__)
LOG.setLevel(INFO)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
state: AppManager = AppManager()
app = FastAPI()
app.add_middleware(
    CORSMiddleware, 
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
# Serve static frontend assets from absolute path to avoid cwd issues
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


@app.get("/")
def read_root():
    return FileResponse(FRONTEND_DIR / "index.html")

@app.post("/game")
def create_party():
    game_id = str(uuid.uuid4())
    state.create_game(game_id)
    return {"game_id": game_id}

@app.get("/game/{game_id}/available_characters")
def available_characters(game_id: str):
    game: LiveClueGame = state.get_game(game_id)
    if not game:
        return {"error": "Game not found"}
    LOG.info(f"Available Characters: {game.available_characters()}")
    return {"available_characters": game.available_characters()}

@app.post("/game/{game_id}/join")
async def join_game(game_id: str, player_name: str, character: str):
    game: LiveClueGame = state.get_game(game_id)
    if not game: 
        return {"error": "Game not found"}
    if character not in [s.value for s in Suspect]:
        return {"error": f"Invalid character selection: {character}"}
    p = Player(player_name, character=Suspect(character))
    wasAdded: bool = game.can_add_player(p)
    if not wasAdded:
        LOG.error("Attempted to add player when game was full.")
        return {"error": "Game is full. Player not added."}
    LOG.info(f"Joining game with player_id: {p.id}")
    return {"player_id": p.id}


@app.get("/game/{game_id}/players")
def list_players(game_id: str):
    """Return a minimal list of players for the given game_id.

    Response: [{"id": <uuid>, "name": <player name>}, ...]
    """
    game: LiveClueGame = state.get_game(game_id)
    if not game:
        return {"error": "Game not found"}
    gs: GameState = game.get_game_state()
    return [{"id": ps.p_id, "name": ps.p_name, "pos": {"r": ps.r_loc, "c": ps.c_loc}}\
            for ps in gs.player_states]



@app.get("/game/{game_id}/valid_moves/{player_id}")
def get_valid_moves(game_id: str, player_id: str):
    """Return valid moves for a player."""
    game: LiveClueGame = state.get_game(game_id)
    if not game:
        return {"error": "Game not found"}
    if not game.is_players_turn(player_id):
        return {"valid_moves": [], "reason": "Not your turn"}
    if player_id not in [p.id for p in game.players]:
        return {"error": f"Player {player_id} not in game {game_id}."}
    
    valid_moves = game.valid_moves(player_id)
    LOG.info(f"Valid moves for {game.get_player_name(player_id)}:\n{valid_moves}")
    return {
        "valid_moves": [{"r": int(r), "c": int(c)} for r, c in valid_moves],
        "current_position": {"r": game.board.p_locs[player_id][0], "c": game.board.p_locs[player_id][1]} if player_id in game.board.p_locs else None
    }

async def handle_start(game: LiveClueGame) -> None:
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

async def handle_chat(payload: dict, game: LiveClueGame, player_id: str) -> None:
    text = payload.get("text", "")
    await game.conn_manager.broadcast({
        "type": "CHAT",
        "player": player_id,
        "text": text
    })

async def send_error(event: str, error: str, websocket: WebSocket) -> None:
    await websocket.send_json({"event": event, "error": error})

async def disprove_suggestion(result: dict, websocket: WebSocket, game: LiveClueGame) -> None:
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

async def make_suggestion(game: LiveClueGame, player_id: str, s: str, w: str) -> dict:
    result = game.make_suggestion(player_id, Suspect(s), Weapon(w))
    if "error" in result:
        send_error("suggest_error", result["error"])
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

async def handle_suggest(game: LiveClueGame, player_id: str, websocket: WebSocket,
                         payload: dict) -> None:
    if not game.is_players_turn(player_id):
        send_error("suggest_error", "Not your turn")
        return
    suspect_value = payload.get("suspect")
    weapon_value = payload.get("weapon")
    if (not suspect_value or not weapon_value
        or not any(suspect_value == s.value for s in Suspect)
        or not any(weapon_value == w.value for w in Weapon)):
        send_error("suggest_error", "Invalid or missing suspect or weapon")
        return
    result = await make_suggestion(game, player_id, suspect_value, weapon_value)
    await disprove_suggestion(result, websocket, game)
    await advance_turn(game)
    LOG.info(f"Suggestion processed for {game.get_player_name(player_id)}")



async def advance_turn(game: LiveClueGame) -> None:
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

async def handle_move(game: LiveClueGame, player_id: str, payload: dict) -> None:
    if not game.is_players_turn(player_id):
        send_error("move_error", f"Not your turn. Turn: {game.get_current_turn_id()}")
        return
    target_r = payload.get("r")
    target_c = payload.get("c")
    if target_r is None or target_c is None:
        send_error("move_error", "Missing target coordinates")
        return
    target_pos = (int(target_r), int(target_c))
    
    was_moved: bool = await game.move_player(player_id, target_pos)
    if not was_moved:
        send_error("move_error", f"Invalid move.")
    

@app.websocket("/ws/{game_id}/{player_id}")
async def websocket_endpoint(websocket: WebSocket, game_id: str, player_id: str):
    await websocket.accept()
    game: LiveClueGame = state.get_game(game_id)
    if not game:
        await websocket.close(code=4000)
        return
    await game.connect_player(player_id, websocket)


    try:
        while True:
            msg = await websocket.receive_json()
            command = msg.get("command")
            payload = msg.get("payload", {})
            LOG.info(f"Received {command} from player {player_id}")

            if command == "START":
                await handle_start(game)
            elif command == "CHAT":
                await handle_chat(payload, game, player_id)
            elif command == "SUGGEST":
                await handle_suggest(game, player_id, websocket, payload)
            elif command == "ACCUSE":
                try:
                    if not game.is_players_turn(player_id):
                        send_error("accuse_error", "Not your turn")
                        continue
                    suspect = payload.get("suspect")
                    weapon = payload.get("weapon")
                    room = payload.get("room")
                    if not suspect or not weapon or not room:
                        send_error("accuse_error", "Missing suspect, weapon, or room")
                        continue

                    # Resolve player name
                    player_name = next((p.name for p in game.get_players() if p.id == player_id), "Player")

                    # Announce accusation
                    accusation_msg = f"⚖️ {player_name} accuses: {suspect} with the {weapon} in the {room}"
                    await game.conn_manager.broadcast({
                        "event": "game_notification",
                        "message": accusation_msg,
                        "type": "accusation",
                        "player_name": player_name
                    })

                    # Compare with solution
                    sol = getattr(game, 'solution', None)
                    if sol and sol.suspects.value == suspect and sol.weapon.value == weapon and sol.room.value == room:
                        # Correct accusation -> game over
                        # Set game over flag on game instance
                        try:
                            setattr(game, "is_over", True)
                        except Exception:
                            pass
                        payload = {
                            "event": "game_notification",
                            "message": f"🏆 {player_name} made a correct accusation and wins!",
                            "type": "win",
                            "winner": player_name,
                            "solution": {"room": sol.room.value, "weapon": sol.weapon.value, "suspect": sol.suspects.value}
                        }
                        await game.conn_manager.broadcast(payload)
                        # Dedicated GAME_OVER event for frontend modal handling
                        await game.conn_manager.broadcast({
                            "event": "GAME_OVER",
                            "winner": player_name,
                            "solution": {"room": sol.room.value, "weapon": sol.weapon.value, "suspect": sol.suspects.value}
                        })
                    else:
                        # Wrong accusation -> disqualify player and advance turn
                        # Mark disqualified on Player object if present
                        for p in game.get_players():
                            if p.id == player_id and hasattr(p, 'is_disqualified'):
                                p.is_disqualified = True
                                break
                        await game.conn_manager.broadcast({
                            "event": "game_notification",
                            "message": f"❌ {player_name}'s accusation was wrong. They are disqualified.",
                            "type": "disqualified",
                            "player_name": player_name
                        })
                        # Advance turn to next non-disqualified player
                        try:
                            game.increment_turn()
                            # Skip disqualified players
                            for _ in range(len(game.get_players())):
                                cur_id = game.get_current_turn_id()
                                cur_player = next((p for p in game.get_players() if p.id == cur_id), None)
                                if cur_player and getattr(cur_player, 'is_disqualified', False):
                                    game.increment_turn()
                                else:
                                    break
                            # Broadcast new turn
                            order = [{"id": p.id, "name": p.name} for p in game.get_players()]
                            current_id = game.get_current_turn_id()
                            await game.conn_manager.broadcast({"event": "turn_update", "current_turn_id": current_id, "order": order})
                        except Exception as e:
                            LOG.error(f"Failed to advance turn after wrong accusation: {e}")
                except Exception as e:
                    LOG.error(f"ACCUSE handling failed: {e}")
                    await websocket.send_json({"event": "accuse_error", "error": str(e)})
            elif command == "MOVE":
                await handle_move(game, player_id, payload)
            elif command == "END_TURN":
                # advance to next player's turn following join order
                try:
                    # If game is over, ignore
                    if getattr(game, "is_over", False):
                        continue
                    players = game.get_players()
                    game.increment_turn()
                    turn_indx = game.turn_indx
                    order = [{"id": p.id, "name": p.name} for p in players]
                    current_id = players[turn_indx].id
                    payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
                    await game.conn_manager.broadcast(payload)
                except Exception as e:
                    LOG.error(f"END_TURN handling failed: {e}")

    except WebSocketDisconnect:
        LOG.info(f"Player {player_id} disconnected")
        state.disconnect_player(game_id, player_id)
        # Broadcast updated players list and a leave notification
        try:
            # Remove player object from game players list and board tracking
            try:
                game.remove_player(player_id)
                # Also remove from any room/passages occupancy if present
                try:
                    grid = game.board.board
                    for r in range(getattr(game.board, 'board_height', 0)):
                        for c in range(getattr(game.board, 'board_width', 0)):
                            space = grid[r, c]
                            # Passageway has single player attr
                            if hasattr(space, 'player') and getattr(space, 'player') is not None and getattr(space.player, 'id', None) == player_id:
                                space.player = None
                            # RoomSpace holds list of players
                            if hasattr(space, 'players') and isinstance(space.players, list):
                                space.players = [p for p in space.players if getattr(p, 'id', None) != player_id]
                except Exception:
                    pass
                # Adjust current turn index if necessary
                try:
                    if game.players:
                        # If turn belonged to disconnected player, advance to next
                        cur_id = getattr(game, 'get_current_turn_id', lambda: None)()
                        if cur_id is None or all(p.id != cur_id for p in game.players):
                            game.increment_turn()
                except Exception:
                    pass
            except Exception as e:
                LOG.error(f"Failed internal cleanup after disconnect: {e}")
            await game.broadcast_game_state()
            await game.conn_manager.broadcast({
                "event": "game_notification",
                "message": f"👋 A player left the game.",
                "type": "player_left"
            })
        except Exception as e:
            LOG.error(f"Failed to broadcast on disconnect: {e}")
    except Exception as e:
        LOG.error(f"Error in WebSocket for {player_id}: {e}")
        state.disconnect_player(game_id, player_id)


@app.get("/internal/broadcasts/{game_id}")
def get_broadcasts(game_id: str):
    """Debug endpoint: return last broadcasts for a game's ConnManager."""
    game = state.get_game(game_id)
    if not game or not hasattr(game, "conn_manager"):
        return {"broadcasts": []}
    return {"broadcasts": game.conn_manager.last_broadcasts}

    
def run (host: str = "127.0.0.1", port: int = 8000, reload: bool = True) -> None:
    uvicorn.run(app, host=host, port=port, reload=reload)
    
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Clue-Less Backend")
    parser.add_argument("--host", "-H", default="127.0.0.1", help="Host to Serve on")
    parser.add_argument("--port", "-p", type=int, default=8000, help="Port to Serve on")
    parser.add_argument("--no-reload", action="store_true", help="Disable auto-reload")
    args = parser.parse_args()
    run(host=args.host, port=args.port, reload= not args.no_reload)
    
