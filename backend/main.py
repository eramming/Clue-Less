from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from AppManager import AppManager
from fastapi.staticfiles import StaticFiles
from pathlib import Path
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
