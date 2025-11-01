from enum import Enum

class GameCommands(str, Enum):
    MOVE = "MOVE",
    SUGGEST = "SUGGEST",
    ACCUSE = "ACCUSE",
    END_TURN = "END_TURN", 
    CHAT = "CHAT",
    START = "START",
    