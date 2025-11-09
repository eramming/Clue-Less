from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from AppManager import AppManager
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from logging import Logger, getLogger, INFO, basicConfig
import uuid, argparse, uvicorn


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
app.mount("/static", StaticFiles(directory="../frontend", html=True), name="frontend")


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
                # Initialize turn pointer and notify all clients
                try:
                    setattr(game, "current_turn_index", 0)
                    players = game.get_players()
                    order = [{"id": p.id, "name": p.name} for p in players]
                    current_id = order[0]["id"] if order else None
                    payload = {"event": "turn_update", "current_turn_id": current_id, "order": order}
                    await state.broadcast(game_id, payload)
                except Exception as e:
                    LOG.error(f"Failed to broadcast initial turn: {e}")

            elif command == "CHAT":
                text = payload.get("text", "")
                await state.broadcast(game_id, {
                    "type": "CHAT",
                    "player": player_id,
                    "text": text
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
    
