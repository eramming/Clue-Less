from typing import Dict
from LiveClueGame import LiveClueGame
from ClueGame import ClueGame
from logging import Logger, getLogger

LOG: Logger = getLogger(__name__)
 
class GameRegistry:
    def __init__(self):
        self.games: Dict[str, ClueGame] = {}

    def create_game(self, game_id: str): 
        self.games[game_id] = LiveClueGame(game_id)

    def get_game(self, game_id: str):
        return self.games.get(game_id)
    
    def start(self, game_id: str) -> None:
        self.get_game(game_id).start()
    
    async def broadcast(self, game_id: str, message: dict):
        game = self.get_game(game_id)
        if not game or not hasattr(game, "conn_manager"):
            return
        await game.conn_manager.broadcast(message)
    
    def remove_game_if_empty(self, game_id: str):
        game = self.games.get(game_id)
        if game and not game.get_players():
            del self.games[game_id]
