from Room import Room
from Weapon import Weapon
from Suspect import Suspect

class Suggestion:

    def __init__(self, weapon: Weapon, room: Room, suspects: Suspect) -> None:
        self.weapon = weapon
        self.room = room
        self.suspects = suspects