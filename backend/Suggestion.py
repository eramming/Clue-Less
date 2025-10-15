from Room import Room
from Weapon import Weapon


class Suggestion:

    def __init__(self, weapon: Weapon, room: Room, murderer: str) -> None:
        self.weapon = weapon
        self.room = room
        self.murderer = murderer