from typing import Dict, List
from fastapi import WebSocket
from LiveClueGame import LiveClueGame
from StubbedClueGame import StubbedClueGame
from ClueGame import ClueGame
from Player import Player

class AppManager:
    def __init__(self):
        self.games: Dict[str, ClueGame] = {}

    def create_game(self, game_id: str):
        self.games[game_id] = StubbedClueGame(game_id)  # eventually use LiveClueGame(game_id)

    def get_game(self, game_id: str):
        return self.games.get(game_id)

    def add_player(self, game_id: str, name: str) -> str:
        game = self.get_game(game_id)
        p = Player(name)
        game.add_player(p)
        return p.id
    
    def connect_player(self, game_id: str, player_id: str, ws: WebSocket) -> None:
        game = self.get_game(game_id)
        if not game:
            return
        game.connect_player(player_id, ws)
    
    def get_players(self, game_id: str) -> List[Player]:
        return self.games[game_id].get_players()
    
    def start(self, game_id: str) -> None:
        self.get_game(game_id).start()

    # def get_or_create_game(self, game_id: str) -> ClueGame:
    #     if game_id not in self.games:
    #         self.games[game_id] = StubbedClueGame(game_id)
    #     return self.games[game_id]
    
    def remove_game_if_empty(self, game_id: str):
        game = self.games.get(game_id)
        if game and not game.get_players():
            del self.games[game_id]
