from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from AppManager import AppManager
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from logging import Logger, getLogger, INFO, basicConfig
import uuid, argparse, uvicorn
from Suspects import Suspects
from Weapon import Weapon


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

""" @app.get("/favicon.ico")
def favicon():
    return FileResponse(FRONTEND_DIR / "favicon.ico") """

@app.post("/game")
def create_party():
    game_id = str(uuid.uuid4())
    state.create_game(game_id)
    return {"game_id": game_id}

@app.post("/game/{game_id}/start/")
def start_game(game_id: str):
    game = state.get_game(game_id)
    if not game:
        return {"error": "Game not found"}

    # Start the game's thread/loop. AppManager.start delegates to the game.start().
    try:
        state.start(game_id)
        return {"status": "started", "game_id": game_id}
    except Exception as e:
        return {"error": f"Failed to start game: {str(e)}"}

@app.post("/game/{game_id}/join")
async def join_game(game_id: str, player_name: str):
    game = state.get_game(game_id)
    if not game: 
        return {"error": "Game not found"}
    
    LOG.info(f"Adding player {player_name} to game {game_id}")
    player_id = state.add_player(game_id, player_name)
    
    # Get updated player list with positions
    players_out = []
    for p in game.get_players():
        LOG.info(f"Player in game {game_id}: {p.id} - {p.name}")
        entry = {"id": p.id, "name": p.name}
        # Check if board exists and has player locations
        if hasattr(game, "board") and game.board and hasattr(game.board, "p_locs"):
            if p.id in game.board.p_locs:
                r, c = game.board.p_locs[p.id]
                entry["pos"] = {"r": int(r), "c": int(c)}
                LOG.info(f"Player {p.name} position: ({r}, {c})")
            else:
                LOG.warning(f"No position found for player {p.name}")
        players_out.append(entry)
    
    LOG.info(f"Prepared player update: {players_out}")
    
    # Broadcast new player joined to all connected clients
    if hasattr(game, "conn_manager"):
        try:
            update_message = {
                "event": "game_state_update",
                "game_state": {"players": players_out}
            }
            # If turns are tracked, include current turn for new joins to sync UI
            try:
                cur_turn_id = getattr(game, "get_current_turn_id", lambda: None)()
                if cur_turn_id:
                    update_message["game_state"]["current_turn_id"] = cur_turn_id
            except Exception:
                pass
            LOG.info(f"Broadcasting update: {update_message}")
            await game.conn_manager.broadcast(update_message)
            # Broadcast notification that player joined
            await game.conn_manager.broadcast({
                "event": "game_notification",
                "message": f"👋 {player_name} joined the game",
                "type": "player_join",
                "player_name": player_name
            })
            LOG.info("Broadcast completed")
        except Exception as e:
            LOG.error(f"Failed to broadcast join update: {e}")
            LOG.exception(e)  # This will log the full stack trace
    else:
        LOG.warning(f"Game {game_id} has no conn_manager, cannot broadcast update")
    
    return {"player_id": player_id}


@app.get("/game/{game_id}/players")
def list_players(game_id: str):
    """Return a minimal list of players for the given game_id.

    Response: [{"id": <uuid>, "name": <player name>}, ...]
    """
    game = state.get_game(game_id)
    if not game:
        return {"error": "Game not found"}
    players = game.get_players()
    out = []
    for p in players:
        entry = {"id": p.id, "name": p.name}
        # If the game has an initialized board, include position info
        board = getattr(game, "board", None)
        if board and hasattr(board, "p_locs") and p.id in board.p_locs:
            r, c = board.p_locs[p.id]
            entry["pos"] = {"r": int(r), "c": int(c)}
        out.append(entry)
    return out


@app.get("/game/{game_id}/valid_moves/{player_id}")
def get_valid_moves(game_id: str, player_id: str):
    """Return valid moves for a player."""
    game = state.get_game(game_id)
    if not game:
        return {"error": "Game not found"}
    
    # Check if it's the player's turn
    current_turn_id = getattr(game, "get_current_turn_id", lambda: None)()
    if current_turn_id != player_id:
        return {"valid_moves": [], "reason": "Not your turn"}
    
    # Get valid moves
    try:
        valid_moves = game.get_valid_moves(player_id)
        return {
            "valid_moves": [{"r": int(r), "c": int(c)} for r, c in valid_moves],
            "current_position": {"r": int(game.board.p_locs[player_id][0]), "c": int(game.board.p_locs[player_id][1])} if player_id in game.board.p_locs else None
        }
    except Exception as e:
        LOG.error(f"Error getting valid moves for {player_id}: {e}")
        return {"error": str(e)}
 
 
@app.websocket("/ws/{game_id}/{player_id}")
async def websocket_endpoint(websocket: WebSocket, game_id: str, player_id: str):
    await websocket.accept()
    LOG.info(f"Player {player_id} connected to game {game_id}")
    game = state.get_game(game_id)
    if not game:
        await websocket.close(code=4000)
        return

    state.connect_player(game_id, player_id, websocket)

    # Send initial player positions to the newly connected player
    try:
        # Get all players with positions
        players_out = []
        for p in game.get_players():
            entry = {"id": p.id, "name": p.name}
            if hasattr(game, "board") and game.board is not None:
                if hasattr(game.board, "p_locs") and p.id in game.board.p_locs:
                    r, c = game.board.p_locs[p.id]
                    entry["pos"] = {"r": int(r), "c": int(c)}
                    LOG.info(f"Found position for {p.name}: ({r}, {c})")
                else:
                    LOG.warning(f"No position found for {p.name} in p_locs")
            else:
                LOG.warning(f"No board initialized yet for game {game_id}")
            players_out.append(entry)
        
        LOG.info(f"Sending initial positions to {player_id}: {players_out}")
        
        # Send current state to the new player
        state_update = {
            "event": "game_state_update",
            "game_state": {"players": players_out}
        }
        # Include current turn if the game tracks it
        try:
            cur_turn_id = getattr(game, "get_current_turn_id", lambda: None)()
            if cur_turn_id:
                state_update["game_state"]["current_turn_id"] = cur_turn_id
        except Exception:
            pass
        await websocket.send_json(state_update)
        LOG.info(f"Sent initial state to {player_id}")
        
        # Broadcast to all connected players (including the new one)
        LOG.info("Broadcasting update to all players")
        await game.conn_manager.broadcast(state_update)
        LOG.info("Broadcast complete")
    except Exception as e:
        LOG.error(f"Failed to send/broadcast initial positions: {e}")

    try:
        while True:
            msg = await websocket.receive_json()
            command = msg.get("command")
            payload = msg.get("payload", {})

            LOG.info(f"Received {command} from player {player_id}")

            if command == "START":
                LOG.info("Game start signal received")
                await state.broadcast(game_id, {"type": "GAME_STARTED"})
                # Broadcast notification that game started
                await state.broadcast(game_id, {
                    "event": "game_notification",
                    "message": "🎮 Game started! First player's turn begins.",
                    "type": "game_start"
                })
                # Initialize turn pointer and notify all clients
                try:
                    setattr(game, "current_turn_index", 0)
                    players = game.get_players()
                    order = [{"id": p.id, "name": p.name} for p in players]
                    current_id = order[0]["id"] if order else None
                    current_name = order[0]["name"] if order else "Player"
                    payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
                    await state.broadcast(game_id, payload)
                    # Notify whose turn it is
                    await state.broadcast(game_id, {
                        "event": "game_notification",
                        "message": f"🎯 It's {current_name}'s turn",
                        "type": "turn_start"
                    })
                except Exception as e:
                    LOG.error(f"Failed to broadcast initial turn: {e}")

            elif command == "CHAT":
                text = payload.get("text", "")
                await state.broadcast(game_id, {
                    "type": "CHAT",
                    "player": player_id,
                    "text": text
                })
            
            elif command == "SUGGEST":
                # Handle suggestion
                try:
                    # Verify it's this player's turn
                    current_turn_id = game.get_current_turn_id()
                    if current_turn_id != player_id:
                        LOG.warning(f"Player {player_id} tried to suggest but it's {current_turn_id}'s turn")
                        await websocket.send_json({
                            "event": "suggest_error",
                            "error": "Not your turn"
                        })
                        continue
                    
                    # Get suspect and weapon from payload
                    suspect_value = payload.get("suspect")
                    weapon_value = payload.get("weapon")
                    
                    if not suspect_value or not weapon_value:
                        await websocket.send_json({
                            "event": "suggest_error",
                            "error": "Missing suspect or weapon"
                        })
                        continue
                    
                    # Convert strings to enum values
                    try:
                        suspect = Suspects(suspect_value)
                        weapon = Weapon(weapon_value)
                    except ValueError as e:
                        await websocket.send_json({
                            "event": "suggest_error",
                            "error": f"Invalid suspect or weapon: {e}"
                        })
                        continue
                    
                    # Get player name
                    player_name = "Player"
                    for p in game.get_players():
                        if p.id == player_id:
                            player_name = p.name
                            break
                    
                    # Make the suggestion
                    result = game.make_suggestion(player_id, suspect, weapon)
                    
                    if "error" in result:
                        await websocket.send_json({
                            "event": "suggest_error",
                            "error": result["error"]
                        })
                        continue
                    
                    # Broadcast suggestion to all players
                    await state.broadcast(game_id, {
                        "event": "game_notification",
                        "message": f"🔍 {player_name} suggests: {result['suggestion']['suspect']} in the {result['suggestion']['room']} with the {result['suggestion']['weapon']}",
                        "type": "suggestion",
                        "player_name": player_name,
                        "suggestion": result["suggestion"]
                    })
                    
                    # If suspect was moved, broadcast that
                    if result.get("suspect_moved"):
                        await state.broadcast(game_id, {
                            "event": "game_notification",
                            "message": f"👤 {result['suspect_player_name']} was moved to the {result['suggestion']['room']}",
                            "type": "suspect_moved"
                        })
                        
                        # Update all players' board state
                        players_out = []
                        for p in game.get_players():
                            entry = {"id": p.id, "name": p.name}
                            if p.id in game.board.p_locs:
                                r, c = game.board.p_locs[p.id]
                                entry["pos"] = {"r": int(r), "c": int(c)}
                            players_out.append(entry)
                        
                        await state.broadcast(game_id, {
                            "event": "game_state_update",
                            "game_state": {"players": players_out}
                        })
                    
                    # Handle disprove result
                    disprove = result.get("disprove", {})
                    if disprove.get("disproved"):
                        # Send private message to suggesting player with card details
                        await websocket.send_json({
                            "event": "disprove_private",
                            "disprover_name": disprove["disprover_name"],
                            "card_type": disprove["card_type"],
                            "card_value": disprove["card_value"]
                        })
                        
                        # Broadcast to all players (without card details)
                        await state.broadcast(game_id, {
                            "event": "game_notification",
                            "message": f"❌ {disprove['disprover_name']} disproved the suggestion",
                            "type": "disprove",
                            "disprover_name": disprove["disprover_name"]
                        })
                    else:
                        # No one could disprove
                        await state.broadcast(game_id, {
                            "event": "game_notification",
                            "message": f"✅ No one could disprove the suggestion!",
                            "type": "no_disprove"
                        })
                    
                    LOG.info(f"Suggestion processed for {player_name}")
                    
                except Exception as e:
                    LOG.error(f"SUGGEST handling failed: {e}")
                    import traceback
                    traceback.print_exc()
                    await websocket.send_json({
                        "event": "suggest_error",
                        "error": str(e)
                    })
            
            elif command == "DISPROVE":
                # TODO: Implement disprove logic
                # When a player disproves, broadcast (hidden card details to suggesting player only):
                # await state.broadcast(game_id, {
                #     "event": "game_notification",
                #     "message": f"❌ {disprover_name} disproved the suggestion",
                #     "type": "disprove",
                #     "disprover_name": disprover_name
                # })
                # If no one can disprove:
                # await state.broadcast(game_id, {
                #     "event": "game_notification",
                #     "message": f"✅ No one could disprove the suggestion!",
                #     "type": "no_disprove"
                # })
                LOG.warning("DISPROVE command not yet implemented")
            
            elif command == "ACCUSE":
                # TODO: Implement accusation logic
                # When implemented, broadcast:
                # await state.broadcast(game_id, {
                #     "event": "game_notification",
                #     "message": f"⚖️ {player_name} made an accusation!",
                #     "type": "accusation",
                #     "player_name": player_name
                # })
                # Then reveal if correct or wrong
                LOG.warning("ACCUSE command not yet implemented")
            
            elif command == "MOVE":
                # Handle player movement
                try:
                    # Verify it's this player's turn
                    current_turn_id = game.get_current_turn_id()
                    if current_turn_id != player_id:
                        LOG.warning(f"Player {player_id} tried to move but it's {current_turn_id}'s turn")
                        await websocket.send_json({
                            "event": "move_error",
                            "error": "Not your turn"
                        })
                        continue
                    
                    # Get target position from payload
                    target_r = payload.get("r")
                    target_c = payload.get("c")
                    if target_r is None or target_c is None:
                        LOG.warning(f"Invalid MOVE payload from {player_id}: {payload}")
                        await websocket.send_json({
                            "event": "move_error",
                            "error": "Missing target coordinates"
                        })
                        continue
                    
                    target_pos = (int(target_r), int(target_c))
                    
                    # Get valid moves for this player
                    valid_moves = game.get_valid_moves(player_id)
                    if target_pos not in valid_moves:
                        LOG.warning(f"Invalid move from {player_id}: {target_pos} not in {valid_moves}")
                        await websocket.send_json({
                            "event": "move_error",
                            "error": f"Invalid move. Valid moves: {valid_moves}"
                        })
                        continue
                    
                    # Execute the move
                    if game.move_player(player_id, target_pos):
                        LOG.info(f"Player {player_id} moved to {target_pos}")
                        
                        # Get player name for notification
                        player_name = "Player"
                        for p in game.get_players():
                            if p.id == player_id:
                                player_name = p.name
                                break
                        
                        # Get updated player positions
                        players_out = []
                        for p in game.get_players():
                            entry = {"id": p.id, "name": p.name}
                            if p.id in game.board.p_locs:
                                r, c = game.board.p_locs[p.id]
                                entry["pos"] = {"r": int(r), "c": int(c)}
                            players_out.append(entry)
                        
                        # Broadcast move notification to all players
                        await state.broadcast(game_id, {
                            "event": "game_notification",
                            "message": f"🚶 {player_name} moved to position ({target_pos[0]}, {target_pos[1]})",
                            "type": "move",
                            "player_id": player_id,
                            "player_name": player_name,
                            "position": {"r": int(target_pos[0]), "c": int(target_pos[1])}
                        })
                        
                        # Broadcast updated positions to all players
                        await state.broadcast(game_id, {
                            "event": "game_state_update",
                            "game_state": {"players": players_out}
                        })
                        
                        # Auto-advance turn after successful move
                        players = game.get_players()
                        if players:
                            cur_idx = getattr(game, "current_turn_index", 0)
                            cur_idx = (cur_idx + 1) % len(players)
                            setattr(game, "current_turn_index", cur_idx)
                            order = [{"id": p.id, "name": p.name} for p in players]
                            current_id = players[cur_idx].id
                            next_player_name = players[cur_idx].name
                            turn_payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
                            await state.broadcast(game_id, turn_payload)
                            # Notify turn change
                            await state.broadcast(game_id, {
                                "event": "game_notification",
                                "message": f"🎯 It's {next_player_name}'s turn",
                                "type": "turn_change"
                            })
                            LOG.info(f"Turn advanced to {current_id}")
                    else:
                        await websocket.send_json({
                            "event": "move_error",
                            "error": "Move failed"
                        })
                except Exception as e:
                    LOG.error(f"MOVE handling failed: {e}")
                    await websocket.send_json({
                        "event": "move_error",
                        "error": str(e)
                    })
            
            elif command == "END_TURN":
                # advance to next player's turn following join order
                try:
                    players = game.get_players()
                    if players:
                        cur_idx = getattr(game, "current_turn_index", 0)
                        cur_idx = (cur_idx + 1) % len(players)
                        setattr(game, "current_turn_index", cur_idx)
                        order = [{"id": p.id, "name": p.name} for p in players]
                        current_id = players[cur_idx].id
                        payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
                        await state.broadcast(game_id, payload)
                except Exception as e:
                    LOG.error(f"END_TURN handling failed: {e}")

    except WebSocketDisconnect:
        LOG.info(f"Player {player_id} disconnected")
        state.disconnect_player(game_id, player_id)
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
    
