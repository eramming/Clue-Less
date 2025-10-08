from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from game_logic import ClueGame
from state_manager import GameStateManager
from fastapi.staticfiles import StaticFiles

import uuid

app = FastAPI()
state = GameStateManager()


app.add_middleware(
    CORSMiddleware, 
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root():
    return {"message"}

@app.post("/start")
def start_game(): 
    game_id = str(uuid.uuid4())
    state.create_game(game_id)
    return {"game_id": game_id}

@app.post("/join/{game_id}")
def join_game(game_id: str, player_name: str):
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
            
app.mount("/", StaticFiles(directory="../frontend", html=True), name="frontend")