from Room import Room
from Weapon import Weapon
from Suspect import Suspect
from typing import Tuple


class Suggestion:

    def __init__(self, weapon: Weapon, room: Room, suspect: Suspect) -> None:
        self.weapon = weapon
        self.room = room
        self.suspect = suspect

    def as_tuple(self) -> Tuple[str, str, str]:
        return (self.suspect.value, self.room.value, self.weapon.value)

    def __eq__(self, obj) -> bool:
        if not isinstance(obj, Suggestion):
            return False
        if obj.suspect != self.suspect or obj.room != self.room or obj.weapon != self.weapon:
            return False
        return True
    
    def __hash__(self):
        hash((self.suspect, self.room, self.weapon))