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

    # --- Convenience helpers for movement/positions ---
    # Note: AppManager manages many games; include game_id to target the right game.
    def move_player(self, game_id: str, player_id: str, direction: str) -> None:
        """Update a player's (r,c) on the game's board by one step in a cardinal direction.
        Keeps within board bounds. Uses Board.move_player for validation.
        """
        game = self.get_game(game_id)
        if not game:
            return

        # Ensure board exists
        if getattr(game, "board", None) is None:
            game.board = Board(game.get_players())

        # Current position (default to (0,0) if missing)
        r, c = game.board.p_locs.get(player_id, (0, 0))

        dr, dc = 0, 0
        if direction == "up":
            dr = -1
        elif direction == "down":
            dr = 1
        elif direction == "left":
            dc = -1
        elif direction == "right":
            dc = 1

        nr = max(0, min(r + dr, game.board.board_height - 1))
        nc = max(0, min(c + dc, game.board.board_width - 1))

        # Attempt the move through Board API (ensures target space exists)
        moved = game.board.move_player(player_id, (nr, nc))
        if not moved:
            # If invalid target (e.g., None cell), keep original location
            game.board.p_locs[player_id] = (r, c)

        try:
            players_info = self.get_players_with_positions(game_id)
            if hasattr(game, "conn_manager"):
                import asyncio
                msg = {"event": "game_state_update", "game_state": {"players": players_info}}
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.create_task(game.conn_manager.broadcast(msg))
                else:
                    asyncio.run(game.conn_manager.broadcast(msg))
        except Exception as e:
            LOG.warning(f"Failed to broadcast move: {e}")

    def get_players_with_positions(self, game_id: str):
        """Return players with current positions as a list of dicts.
        Each entry: {id, name, x, y} where x is column (c), y is row (r).
        """
        game = self.get_game(game_id)
        if not game:
            return []

        # Ensure board exists to provide positions
        if getattr(game, "board", None) is None:
            game.board = Board(game.get_players())

        players = []
        for p in game.get_players():
            r, c = game.board.p_locs.get(p.id, (0, 0))
            players.append({
                "id": str(p.id),
                "name": p.name,
                "x": int(c),
                "y": int(r),
            })
        return players

    #def get_or_create_game(self, game_id: str) -> ClueGame:
    #     if game_id not in self.games:
    #         self.games[game_id] = StubbedClueGame(game_id)
    #     return self.games[game_id]
    
    async def broadcast(self, game_id: str, message: dict):
        game = self.get_game(game_id)
        if not game or not hasattr(game, "conn_manager"):
            return
        await game.conn_manager.broadcast(message)
    
    def remove_game_if_empty(self, game_id: str):
        game = self.games.get(game_id)
        if game and not game.get_players():
            del self.games[game_id]
