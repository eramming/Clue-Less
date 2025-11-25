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
    def can_add_player(self, p: Player) -> bool:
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