from uuid import uuid4
from Suggestion import Suggestion
from Weapon import Weapon
from Room import Room
from Suspect import Suspect
from typing import List, Union


class Player:
    def __init__(self, name: str, character: Union[Suspect, None] = None):
        self.id: str = str(uuid4())
        self.name: str = name
        self.cards: List[Union[Weapon, Room, Suspect]] = []
        self.is_disqualified: bool = False
        self.character: Suspect = character

    def set_cards(self, cards: Suggestion) -> None:
        self.cards = cards

    def set_disqualified(self) -> None:
        self.is_disqualified = True

    def clear_hand(self) -> None:
        self.cards = []

    def __str__(self) -> str:
        return self.name
    
    def __eq__(self, other) -> bool:
        if not isinstance(other, Player):
            return False
        return self.id == other.id

    def __hash__(self):
        return hash(self.id)