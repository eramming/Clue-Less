from abc import ABC, abstractmethod
from Player import Player
from fastapi import WebSocket
from typing import List


class ClueGame(ABC):

    def __init__(self, game_id: str):
        self.game_id: str = game_id

    @abstractmethod
    def can_add_player(self, p: Player) -> bool:
        pass

    @abstractmethod
    def connect_player(self, p_id: str, ws: WebSocket) -> None:
        pass

    @abstractmethod
    def get_players(self) -> List[Player]:
        pass