from typing import Dict, List
from Board import Board
from fastapi import WebSocket
from LiveClueGame import LiveClueGame
from ClueGame import ClueGame
from Player import Player
from logging import Logger, getLogger

LOG: Logger = getLogger(__name__)
 
class AppManager:
    def __init__(self):
        self.games: Dict[str, ClueGame] = {}

    def create_game(self, game_id: str): 
        self.games[game_id] = LiveClueGame(game_id)

    def get_game(self, game_id: str):
        return self.games.get(game_id)

    def add_player(self, game_id: str, name: str) -> str:
        game = self.get_game(game_id)
        if not game:
            LOG.error(f"Game {game_id} not found")
            raise ValueError(f"Game {game_id} not found")
        
        # Create and add the new player
        p = Player(name)
        wasAdded: bool = game.add_player(p)
        if wasAdded:
            LOG.info(f"Added player {name} (ID: {p.id}) to game {game_id}")
            self.initialize_game(game, game_id)
            return p.id
        return None


    def initialize_game(self, game: LiveClueGame, game_id: str) -> None:
        # Re-deal cards to all players whenever someone joins
        try:
            if not hasattr(game, "solution") or game.solution is None:
                LOG.info(f"Generating solution for game {game_id}")
                game.solution = game._generate_rand_soln()
            LOG.info(f"Re-dealing cards to all players in game {game_id}")
            game._deal_cards()
        except Exception as e:
            LOG.error(f"Error dealing cards: {str(e)}")

        # Initialize board if it doesn't exist, or update existing board for new player
        try:
            if getattr(game, "board", None) is None:
                LOG.info(f"Initializing new board for game {game_id}")
                game.board = Board(game.get_players(), None)
            else:
                # Get existing positions
                existing_positions = {}
                if hasattr(game.board, "p_locs"):
                    existing_positions = game.board.p_locs.copy()
                    LOG.info(f"Preserving existing positions: {existing_positions}")
                
                # Create new board with all players, preserving existing positions
                LOG.info(f"Updating board for new player in game {game_id}")
                game.board = Board(game.get_players(), existing_positions)
                LOG.info(f"Updated board positions: {game.board.p_locs}")

            # Prepare player data for broadcast
            players_out = []
            for pl in game.get_players():
                entry = {"id": pl.id, "name": pl.name}
                if hasattr(game.board, "p_locs") and pl.id in game.board.p_locs:
                    r, c = game.board.p_locs[pl.id]
                    entry["pos"] = {"r": int(r), "c": int(c)}
                    LOG.info(f"Player {pl.name} position: ({r}, {c})")
                players_out.append(entry)

            # Attempt to broadcast the update
            if hasattr(game, "conn_manager") and getattr(game, "conn_manager") is not None:
                LOG.info(f"Broadcasting player update for game {game_id}")
                state_update = {
                    "event": "game_state_update",
                    "game_state": {"players": players_out}
                }
                
                try:
                    loop = getattr(game.conn_manager, 'loop', None)
                    if loop and loop.is_running():
                        import asyncio as _asyncio
                        _asyncio.run_coroutine_threadsafe(
                            game.conn_manager.broadcast(state_update), 
                            loop
                        )
                        LOG.info("Broadcast scheduled on existing loop")
                    else:
                        LOG.info("No running loop found, trying current event loop")
                        try:
                            import asyncio as _asyncio
                            cur_loop = _asyncio.get_event_loop()
                            if cur_loop.is_running():
                                cur_loop.create_task(game.conn_manager.broadcast(state_update))
                                LOG.info("Broadcast scheduled on current loop")
                            else:
                                LOG.warning("No running event loop available for broadcast")
                        except RuntimeError:
                            LOG.warning("No event loop available for broadcast")
                except Exception as e:
                    LOG.error(f"Failed to schedule broadcast: {str(e)}")

        except Exception as e:
            LOG.error(f"Error initializing/updating board: {str(e)}")
    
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
