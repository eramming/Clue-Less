from abc import ABC, abstractmethod
from threading import Thread
from Player import Player


class ClueGame(ABC, Thread):

    @abstractmethod
    def add_player(self, p: Player) -> None:
        pass

    @abstractmethod
    def play_turn(self, player: Player) -> None:
        pass