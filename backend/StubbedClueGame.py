from ClueGame import ClueGame
from typing import List, override
from Player import Player
from Board import Board
from Room import Room
from Weapon import Weapon
from Suggestion import Suggestion
from ConnManager import ConnManager
from fastapi import WebSocket
from logging import Logger, getLogger

LOG: Logger = getLogger(__name__)


class StubbedClueGame(ClueGame):
    '''A lightweight version of the game for initial testing.'''
        
    def __init__(self, game_id: str) -> None:
        super().__init__(game_id)
        self.board: Board = None
        self.players: List[Player] = []
        self.conn_manager: ConnManager = ConnManager()
        # give conn_manager a back-reference to this game for validation
        try:
            self.conn_manager.game = self
        except Exception:
            pass
        self.up_next: int = 0
        self.unsolved: bool = True
        self.solution: Suggestion = None

    @override
    def add_player(self, p: Player) -> None:
        # TODO: Either move this method to a different class, or check if the game is active.
        self.players.append(p)
        LOG.info(f"Added player {p.name}. Player count = {len(self.players)}")

    @override
    def connect_player(self, p_id: str, ws: WebSocket) -> None:
        # TODO: Might want some guards against connecting mid-game.
        self.conn_manager.connect_player(p_id, ws)
        LOG.info(f"Connected player {p_id}")

    @override
    def get_players(self) -> List[Player]:
        return self.players

    
    @override
    def run(self):
        if len(self.players) == 0:
            LOG.error(f"Game started with zero players. Game immediately ended.")
            return
        # Initialize solution and board
        self.solution = Suggestion(Weapon.CANDLESTICK, Room.BALLROOM, self.players[0])
        self.board = Board(self.players)

        # Run a limited number of rounds for the stubbed game to avoid
        # immediately ending. The real game logic will decide when to end
        # based on accusations or other win conditions. Here we run up to
        # MAX_ROUNDS cycles and honor self.unsolved if another part of the
        # system sets it to False.
        MAX_ROUNDS = 50
        rounds = 0
        while self.unsolved and rounds < MAX_ROUNDS:
            try:
                self.play_turn(self.players[self.up_next])
            except Exception as e:
                LOG.error(f"Error during play_turn: {e}")
            self.up_next = (self.up_next + 1) % len(self.players)
            rounds += 1

        # If someone solved it set winner accordingly; otherwise pick last player
        winner = None
        if not self.unsolved:
            winner = self.players[(self.up_next-1) % len(self.players)]
        else:
            winner = self.players[(self.up_next-1) % len(self.players)]
        self.end_game(winner)

    def play_turn(self, player: Player) -> None:
        # Lightweight placeholder turn for the stubbed game:
        # simply log that the player's turn occurred and end the game after one turn
        LOG.info(f"Stubbed turn for player {player.name}")
        # For the skeletal flow we do not automatically end the game here; keep
        # the stub running for multiple turns so players can interact.

    def end_game(self, winner: Player) -> None:
        LOG.info(f"Game {self.game_id} ended. Winner: {winner.name}")
        # Clean up connections
        try:
            # ConnManager.broadcast is async; schedule it on the server's event loop
            import asyncio
            loop = getattr(self.conn_manager, 'loop', None)
            coro = self.conn_manager.broadcast({"event": "game_end", "winner": winner.name})
            if loop:
                try:
                    asyncio.run_coroutine_threadsafe(coro, loop)
                except Exception:
                    # fallback: try create_task on running loop
                    try:
                        loop.create_task(coro)
                    except Exception:
                        pass
            else:
                # If no event loop reference, try to schedule in current thread's loop
                try:
                    asyncio.get_event_loop().create_task(coro)
                except Exception:
                    # As a last resort, log and ignore
                    LOG.warning("Could not schedule game_end broadcast; no event loop available.")
        except Exception:
            pass