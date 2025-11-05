from Room import Room
from Weapon import Weapon
from Suspects import Suspects

class Suggestion:

    def __init__(self, weapon: Weapon, room: Room, suspects: Suspects) -> None:
        self.weapon = weapon
        self.room = room
        self.suspects = suspects