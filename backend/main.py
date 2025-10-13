from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from enums import GameCommands
from game_manager import GameManager
from game_state import GameState
import uuid, os

app = FastAPI(static_directory="frontend")
manager = GameManager()

app.add_middleware(
    CORSMiddleware, 
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/join/{game_id}")
async def join_game(game_id: str, player_id: str = Query(...)):
    game: GameState = manager.get_or_create_game(game_id)
    
    if player_id in game.players:
        raise HTTPException(status_code=400, detail="Player ID already connected. Try another")
    
    response = {
        "message": f"Player '{player_id}' joined game '{game_id}'",
        "websocket_url": f"ws/{game_id}/{player_id}",
        "current_players": list(game.players.keys())
    }
    
    await game.broadcast(response)
    return response
 
@app.websocket("/ws/{game_id}/{player_id}")
async def websocket_endpoint(websocket: WebSocket, game_id: str, player_id: str):
    game = manager.get_or_create_game(game_id)
    await websocket.accept()
    game.connect_player(game_id, websocket)
    try:
        while True:
            data = await websocket.receive_json()
            cmd = data.get("command")
            payload = data.get("payload", {})
            
            # Conditonally Check each Command
            if cmd == GameCommands.MOVE:
               result = game.process_move(player_id, payload)
            # TODO: More Command handling
            else:
                result= {"error": f"Unknown Command: {cmd}"}
            await game.broadcast(result)
    except WebSocketDisconnect:
       game.disconnect_player(player_id)
       manager.remove_game_if_empty(game_id)

frontend_dir = os.path.join(os.path.dirname(__file__), "../frontend")
app.mount("/", StaticFiles(directory="../frontend", html=True), name="frontend")
