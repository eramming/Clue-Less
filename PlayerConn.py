from Action import Action
from Suggestion import Suggestion
from typing import List, Tuple, Union
from Room import Room
from Weapon import Weapon
from Player import Player

# Holds an active socket connection to a single player
class PlayerConn:

    def __init__(self) -> None:
        self.has_quit: bool = False
        self.left_party: bool = False
    
    # TODO: Send location and suggestion updates to player
    def share_updates(self, action: Action) -> None:
        raise NotImplementedError()
    
    # TODO: Returns the movement and suggestion of the player
    def get_player_action(self) -> Action:
        raise NotImplementedError()
    
    def give_movement_options(self, options: List[Tuple]) -> None:
        raise NotImplementedError()
    
    def send_evidence(self, ev: Union[Room, Weapon, Player, None]) -> None:
        raise NotImplementedError()
    
    def get_accusation(self) -> Suggestion:
        raise NotImplementedError()
    
    # Leave an active game.
    def quit(self) -> None:
        raise NotImplementedError()
    
    # Leave a party
    def leave_party(self) -> None:
        raise NotImplementedError()