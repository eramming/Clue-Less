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

@app.get("/favicon.ico")
def favicon():
    return FileResponse(FRONTEND_DIR / "favicon.ico")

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
def join_game(game_id: str, player_name: str):
    game = state.get_game(game_id)
    if not game: 
        return {"error": "Game not found"}
    player_id = state.add_player(game_id, player_name)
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
        players = game.get_players_with_positions()
        LOG.info(f"Sending initial positions to {player_id}: {players}")
        await websocket.send_json({
            "type": "UPDATE_POSITIONS",
            "players": players
        })
    except Exception as e:
        LOG.error(f"Failed to send initial positions: {e}")

    try:
        while True:
            msg = await websocket.receive_json()
            command = msg.get("command")
            payload = msg.get("payload", {})

            LOG.info(f"Received {command} from player {player_id}")

            # Handle basic commands
            if command == "ROLL":
                roll_value = payload.get("value")
                LOG.info(f"Player {player_id} rolled a {roll_value}")
                await state.broadcast(game_id, {
                    "type": "ROLL_RESULT",
                    "player": player_id,
                    "value": roll_value
                })

            elif command == "MOVE":
                direction = payload.get("direction")
                LOG.info(f"Moving player {player_id} in direction {direction}")
                game.move_player(player_id, direction)
                players = game.get_players_with_positions()
                LOG.info(f"Broadcasting updated positions: {players}")
                await state.broadcast(game_id, {
                    "type": "UPDATE_POSITIONS",
                    "players": players
                })

            elif command == "START":
                LOG.info("Game start signal received")
                await state.broadcast(game_id, {"type": "GAME_STARTED"})

            elif command == "CHAT":
                text = payload.get("text", "")
                await state.broadcast(game_id, {
                    "type": "CHAT",
                    "player": player_id,
                    "text": text
                })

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
    
