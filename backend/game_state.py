from typing import Dict
from fastapi import WebSocket
from board_state import BoardState

class GameState:
    def __init__(self, game_id: str):
        self.game_id = game_id
        self.players: Dict[str, WebSocket] = {}
        self.board_state: Dict[str, BoardState] = {} #TODO Flesh out board state
    
    def connect_player(self, player_id: str, websocket: WebSocket):
        self.players[player_id] = websocket
        
    def disconnect_player(self, player_id: str):
        # TODO: add logic to display notice to disonnected player, if forced
        self.players.pop(player_id, None)
        
    async def broadcast(self, message: dict):
        # TODO more logic here to log which players were not able to get the broadcast
        for ws in list(self.players.values()):
            try:
                await ws.send_json(message)
            except Exception:
                pass
            
    def process_move(self, player_id: str, payload: dict) -> dict:
       # TODO Think through how we're going to handle moves
       raise NotImplementedError