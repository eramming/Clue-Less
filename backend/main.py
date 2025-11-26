from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from GameRegistry import GameRegistry
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from GameState import GameState
from Player import Player
from logging import Logger, getLogger, INFO, basicConfig
import uuid, argparse, uvicorn
from Suspect import Suspect
from LiveClueGame import LiveClueGame
from PlayerSession import PlayerSession


basicConfig(
    level=INFO,  # root level
)
LOG: Logger = getLogger(__name__)
LOG.setLevel(INFO)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
state: GameRegistry = GameRegistry()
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
    

@app.websocket("/ws/{game_id}/{player_id}")
async def websocket_endpoint(websocket: WebSocket, game_id: str, player_id: str):
    await websocket.accept()
    game: LiveClueGame = state.get_game(game_id)
    if not game:
        await websocket.close(code=4000)
        return
    
    await game.connect_player(player_id, websocket)
    p_sesh = PlayerSession(game, player_id, websocket)
    await p_sesh.run()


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
    
