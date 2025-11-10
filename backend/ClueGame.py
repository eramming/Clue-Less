from abc import ABC, abstractmethod
from threading import Thread
from Player import Player
from fastapi import WebSocket
from Suggestion import Suggestion
from typing import List


class ClueGame(ABC, Thread):

    def __init__(self, game_id: str):
        # Initialize underlying Thread so subclasses can call start()
        Thread.__init__(self)
        self.daemon = True
        self.game_id: str = game_id

    @abstractmethod
    def add_player(self, p: Player) -> bool:
        pass

    @abstractmethod
    def connect_player(self, p_id: str, ws: WebSocket) -> None:
        pass

    @abstractmethod
    def play_turn(self, player: Player) -> None:
        pass

    @abstractmethod
    def get_players(self) -> List[Player]:
        pass

    @abstractmethod
    def _generate_rand_soln(self) -> Suggestion:
        pass

    @abstractmethod
    def is_initialized() -> bool:
        pass

    @abstractmethod
    def initialize() -> None:
        pass