from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from AppManager import AppManager
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader
from typing import List
from Player import Player
from pathlib import Path
import html
from logging import Logger, getLogger, INFO, basicConfig
import uuid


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
jinja_env = Environment(loader=FileSystemLoader(FRONTEND_DIR / "templates"))
app.mount("/static", StaticFiles(directory="../frontend", html=True), name="frontend")


@app.get("/")
def read_root():
    return FileResponse(FRONTEND_DIR / "index.html")

@app.post("/game")
def create_party():
    game_id = str(uuid.uuid4())
    state.create_game(game_id)
    return {"game_id": game_id}

@app.post("/game/{game_id}/start/")
def start_game(game_id: str):
    state.start(game_id)
    raise NotImplementedError("Should start the already created game.")

@app.post("/game/{game_id}/join")
def join_game(game_id: str, player_name: str):
    LOG.info(f"GameId: {game_id}, PlayerName: {player_name}")
    game = state.get_game(game_id)
    if not game: 
        return {"error": "Game not found"}
    player_id = state.add_player(game_id, player_name)
    return {"player_id": player_id}


# TODO: Add a start mechanism from this page.
# TODO: Bonus points for adding a 'ready up' stage, then only
# allowing 'start' after all players are 'ready'
@app.get("/game/{game_id}/lobby")
def lobby(game_id: str):
    players: List[Player] = state.get_players(game_id)
    players_html: str = "\n".join(f"<li>{html.escape(p.name)}</li>" for p in players)
    players_html = "\n" + players_html + "\n" if players_html != "" else ""
    # Load the desired template
    template = jinja_env.get_template('lobby.html')
    data = {
        'game_id': game_id,
        'players_list': players_html
    }
    return HTMLResponse(template.render(data))
 
 
@app.websocket("/ws/{game_id}/{player_id}")
async def websocket_endpoint(websocket: WebSocket, game_id: str, player_id: str):
    await websocket.accept()
    state.connect_player(game_id, player_id, websocket)
    try:
        while True:
            data = await websocket.receive_json()
            result = state.process_move(game_id, player_id, data)
            await state.broadcast(game_id, result)
    except WebSocketDisconnect:
       state.disconnect_player(game_id, player_id) 
