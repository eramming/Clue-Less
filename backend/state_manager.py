from typing import Dict
from game_logic import ClueGame

class GameStateManager:
    def __init__(self):
        self.games: Dict[str, ClueGame] = {}
        self.connections: Dict[str, Dict[str, object]] = {}

    def create_game(self, game_id: str):
        self.games[game_id] = ClueGame()
        self.connections[game_id] = {}

    def get_game(self, game_id: str):
        return self.games.get(game_id)

    def add_player(self, game_id: str, name: str):
        game = self.get_game(game_id)
        player_id = game.add_player(name)
        return player_id

    def connect_player(self, game_id: str, player_id: str, websocket):
        self.connections[game_id][player_id] = websocket

    def disconnect_player(self, game_id: str, player_id: str):
        if player_id in self.connections[game_id]:
            del self.connections[game_id][player_id]

    async def broadcast(self, game_id: str, message: dict):
        """Send updates to all players in the game."""
        for ws in self.connections[game_id].values():
            await ws.send_json(message)

    def process_move(self, game_id: str, player_id: str, data: dict):
        game = self.get_game(game_id)
        return game.make_move(player_id, data)
