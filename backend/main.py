from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from GameStateManager import GameStateManager
from fastapi.staticfiles import StaticFiles
from typing import List
from Player import Player
import html
from logging import Logger, getLogger, INFO, basicConfig
import uuid

basicConfig(
    level=INFO,  # root level
)
LOG: Logger = getLogger(__name__)
LOG.setLevel(INFO)

app = FastAPI()
state: GameStateManager = GameStateManager()


app.add_middleware(
    CORSMiddleware, 
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

landing_html = """
<!DOCTYPE html>
<html>
    <head>
        <title>Landing Page</title>
    </head>
    <body>
        <h1>Clueless by Pale Interior</h1>
        <form id=createPartyForm method="post">
            <label for="createPName">Player Name:</label>
            <input type="text" id="createPName" name="createPName">
            <input type="submit" value="Create a Party!">
        </form>
        <form id=joinPartyForm method="post">
            <label for="joinPName">Player Name:</label>
            <input type="text" id="joinPName" name="joinPName">
            <label for="partyId">Party Id:</label>
            <input type="text" id="partyId" name="partyId">
            <input type="submit" value="Join Party!">
        </form>
        <script type="text/javascript">
            const joinGameEnterLobby = async (game_id, player_name) => {
                try {
                const path = '/join/' + game_id + '?player_name=' + player_name
                const response = await fetch(path, {
                    method: 'POST'
                });
                if (!response.ok) {
                    console.error('Join failed:', await response.text());
                    return;
                }
                const data = await response.json();
                console.log('Response:', data);

                // Go To /gameLobby/game_id
                window.location.href = '/gameLobby/' + game_id;
                } catch (error) {
                console.error('Error:', error);
                }
            };
            const createForm = document.getElementById('createPartyForm');
            createForm.addEventListener('submit', async (e) => {
                e.preventDefault();
                const createNameRaw = document.getElementById('createPName').value.trim();
                if (!createNameRaw) return; // no navigation on empty input
                const playerName = encodeURIComponent(createNameRaw)
                try {
                const response = await fetch('/createParty', {
                    method: 'POST'
                });
                const data = await response.json();
                const game_id = data["game_id"]
                console.log('Response:', data);

                joinGameEnterLobby(game_id, playerName);
                } catch (error) {
                console.error('Error:', error);
                }
            });
            const joinForm = document.getElementById('joinPartyForm');
            joinForm.addEventListener('submit', async (e) => {
                e.preventDefault();
                const partyIdRaw = document.getElementById('partyId').value.trim();
                const joinNameRaw = document.getElementById('joinPName').value.trim();
                if (!partyIdRaw || !joinNameRaw) return;  // no navigation on empty input
                const partyId = encodeURIComponent(partyIdRaw);
                const playerName = encodeURIComponent(joinNameRaw)
                joinGameEnterLobby(partyId, playerName);
            });
        </script>
    </body>
</html>
"""

@app.get("/")
def read_root():
    return HTMLResponse(landing_html)

@app.post("/createParty")
def create_party():
    game_id = str(uuid.uuid4())
    state.create_game(game_id)
    return {"game_id": game_id}

@app.post("/start/{game_id}")
def start_game(): 
    raise NotImplementedError("Should start the already created game.")

@app.post("/join/{game_id}")
def join_game(game_id: str, player_name: str):
    game = state.get_game(game_id)
    if not game: 
        return {"error": "Game not found"}
    player_id = state.add_player(game_id, player_name)
    return {"player_id": player_id}


# TODO: Add a start mechanism from this page.
# TODO: Bonus points for adding a 'ready up' stage, then only
# allowing 'start' after all players are 'ready'
@app.get("/gameLobby/{game_id}")
def lobby(game_id: str):
    players: List[Player] = state.get_players(game_id)
    players_html: str = "\n".join(f"<li>{html.escape(p.name)}</li>" for p in players)
    players_html = "\n" + players_html + "\n" if players_html != "" else ""
    lobby_html = f"""
        <!DOCTYPE html>
        <html>
            <head>
                <title>Game Lobby</title>
            </head>
            <body>
                <h1>Game Lobby: {game_id}</h1>
                <h2 id="player-list-hdr">Players:</h2>
                <ul aria-labelledby="player-list" id="players-list">{players_html}</ul>
            </body>
        </html>
    """
    return HTMLResponse(lobby_html)
 
 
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