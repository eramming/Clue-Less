from uuid import uuid4
from Suggestion import Suggestion


class Player:
    def __init__(self, name: str):
        self.id: str = str(uuid4())
        self.name: str = name
        self.cards: Suggestion = None
        self.is_disqualified: bool = False

    def set_cards(self, cards: Suggestion) -> None:
        self.cards = cards

    def set_disqualified(self) -> None:
        self.is_disqualified = True

    def __str__(self) -> str:
        return self.name