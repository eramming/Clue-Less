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
        self.up_next: int = 0
        self.unsolved: bool = True
        self.solution: Suggestion = None

    @override
    def add_player(self, p: Player) -> bool:
        # TODO: Either move this method to a different class, or check if the game is active.
        self.players.append(p)
        LOG.info(f"Added player {p.name}. Player count = {len(self.players)}")
        return True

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
        self.solution = Suggestion(Weapon.CANDLESTICK, Room.BALLROOM, self.players[0])
        self.board = Board(self.players)
        while self.unsolved:
            self.play_turn(self.players[self.up_next])
            self.up_next = (self.up_next + 1) % len(self.players)
        winner = self.players[(self.up_next-1)%len(self.players)]
        self.end_game(winner)

    def play_turn(self, player: Player) -> None:
        # TODO: Figure out how to make a very lightweight turn
        # for the initial skeletal gameplay.
        # For inspiration, look to LiveClueGame.py for a more complete implementation.
        raise NotImplementedError()
    
    @override
    def _generate_rand_soln(self) -> Suggestion:
        raise NotImplementedError()
    
    @override
    def is_initialized() -> bool:
        pass

    @override
    def initialize() -> None:
        pass

    def end_game(self) -> None:
        raise NotImplementedError()