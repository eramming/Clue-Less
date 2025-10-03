from uuid import uuid4

class Player:
    def __init__(self, name: str):
        self.id: str = str(uuid4())
        self.name: str = name

    def __str__(self) -> str:
        return self.name