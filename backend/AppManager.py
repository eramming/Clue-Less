from typing import Dict
from LiveClueGame import LiveClueGame
from ClueGame import ClueGame
from logging import Logger, getLogger

LOG: Logger = getLogger(__name__)
 
class AppManager:
    def __init__(self):
        self.games: Dict[str, ClueGame] = {}

    def create_game(self, game_id: str): 
        self.games[game_id] = LiveClueGame(game_id)

    def get_game(self, game_id: str):
        return self.games.get(game_id)
        
    def disconnect_player(self, game_id: str, player_id: str):
        """Remove a player’s WebSocket from the game’s active connections."""
        game = self.get_game(game_id)
        if not game:
            LOG.warning(f"Tried to disconnect player {player_id} from unknown game {game_id}")
        return

        if hasattr(game, "conn_manager") and hasattr(game.conn_manager, "disconnect_player"):
            game.conn_manager.disconnect_player(player_id)
            LOG.info(f"Disconnected player {player_id} from game {game_id}")
        elif hasattr(game, "conn_manager") and hasattr(game.conn_manager, "disconnect"):
            game.conn_manager.disconnect(player_id)
            LOG.info(f"Disconnected player {player_id} from game {game_id} (fallback)")
        else:
            LOG.warning(f"No valid disconnect method found for game {game_id}")
    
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
