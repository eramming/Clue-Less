from Weapon import Weapon
from Player import Player
from typing import Tuple, List, Union
from Room import Room


class BoardSpace:
    def __init__(self) -> None:
        self.room: Union[Room, None] = None
        self.players: List[Player] = []
        self.weapon: Union[Weapon, None] = None

    def __str__(self) -> str:
        label: str = "passageway" if not self.room else self.room.value
        ppl: str = ",".join(str(p) for p in self.players)
        wpn: str = "n/a" if not self.weapon else self.weapon.value
        return "r:" + label + " | p:[" + ppl + "] | w:" + wpn + "  "