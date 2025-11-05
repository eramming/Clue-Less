from typing import Dict, List
import asyncio
from Board import Board
from fastapi import WebSocket
from LiveClueGame import LiveClueGame
from StubbedClueGame import LOG, StubbedClueGame
from ClueGame import ClueGame
from Player import Player
 
class AppManager:
    def __init__(self):
        self.games: Dict[str, ClueGame] = {}

    def create_game(self, game_id: str):
        #self.games[game_id] = StubbedClueGame(game_id)  
        self.games[game_id] = LiveClueGame(game_id)

    def get_game(self, game_id: str):
        return self.games.get(game_id)

    def add_player(self, game_id: str, name: str) -> str:
        game = self.get_game(game_id)
        p = Player(name)
        game.add_player(p)
        # If the game's board hasn't been created yet, initialize it so players
        # have starting positions immediately after joining. This keeps the
        # frontend able to display/move players before the game "starts." 
        try:
            if getattr(game, "board", None) is None:
                # initialize board with current players
                game.board = Board(game.get_players())
                # broadcast initial positions to connected clients if possible
                players_out = []
                for pl in game.get_players():
                    entry = {"id": pl.id, "name": pl.name}
                    if hasattr(game.board, "p_locs") and pl.id in game.board.p_locs:
                        r, c = game.board.p_locs[pl.id]
                        entry["pos"] = {"r": int(r), "c": int(c)}
                    players_out.append(entry)
                if hasattr(game, "conn_manager") and getattr(game, "conn_manager") is not None:
                    try:
                        loop = getattr(game.conn_manager, 'loop', None)
                        # Try to schedule the broadcast on the manager's loop if available
                        if loop:
                            try:
                                import asyncio as _asyncio
                                _asyncio.run_coroutine_threadsafe(game.conn_manager.broadcast({"event": "game_state_update", "game_state": {"players": players_out}}), loop)
                            except Exception:
                                try:
                                    loop.create_task(game.conn_manager.broadcast({"event": "game_state_update", "game_state": {"players": players_out}}))
                                except Exception:
                                    pass
                        else:
                            # No stored loop; try to use the current event loop if running
                            try:
                                import asyncio as _asyncio
                                cur_loop = _asyncio.get_event_loop()
                                if cur_loop.is_running():
                                    cur_loop.create_task(game.conn_manager.broadcast({"event": "game_state_update", "game_state": {"players": players_out}}))
                                else:
                                    # As a last resort run it synchronously
                                    _asyncio.run(game.conn_manager.broadcast({"event": "game_state_update", "game_state": {"players": players_out}}))
                            except Exception:
                                pass
                    except Exception:
                        pass
        except Exception:
            # if anything goes wrong during board init, ignore and continue
            pass
        return p.id
    
    def connect_player(self, game_id: str, player_id: str, ws: WebSocket) -> None:
        game = self.get_game(game_id)
        if not game:
            return
        game.connect_player(player_id, ws)
        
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
            # some versions may just use 'disconnect'
            game.conn_manager.disconnect(player_id)
            LOG.info(f"Disconnected player {player_id} from game {game_id} (fallback)")
        else:
            LOG.warning(f"No valid disconnect method found for game {game_id}")

    def get_players(self, game_id: str) -> List[Player]:
        return self.games[game_id].get_players()
    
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
