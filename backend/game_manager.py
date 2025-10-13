from typing import Dict
from game_state import GameState

class GameManager:
    def __init__(self):
        self.games: Dict[str, GameState] = {}
        
    def get_or_create_game(self, game_id: str) -> GameState:
        if game_id not in self.games:
            self.games[game_id] = GameState(game_id)
        return self.games[game_id]
    
    def remove_game_if_empty(self, game_id: str):
        game = self.games.get(game_id)
        if game and not game.players:
            del self.games[game_id]