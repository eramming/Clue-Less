from Weapon import Weapon
from Player import Player
from typing import List, Union, Optional
from Room import Room


class BoardSpace:
    def __init__(self) -> None:
        pass
    
class Passageway(BoardSpace):
    
    def __init__(self) -> None:
        super().__init__()
        self.player: Optional[Player] = None

    def set_player(self, p: Player) -> None:
        self.player = p

    def __str__(self) -> str:
        p = self.player if self.player else ""
        return f"----{p}----"


class RoomSpace(BoardSpace):

    def __init__(self, room: Room) -> None:
        super().__init__()
        self.room: Room = room
        self.players: List[Player] = []
        self.weapon: Union[Weapon, None] = None

    def add_player(self, p: Player) -> None:
        self.players.append(p)

    def remove_player(self, id: str) -> None:
        self.players = [p for p in self.players if p.id != id]

    def __str__(self) -> str:
        ppl: str = ",".join(str(p) for p in self.players)
        wpn: str = "n/a" if not self.weapon else self.weapon.value
        return f"{self.room.value}({ppl})({wpn})"