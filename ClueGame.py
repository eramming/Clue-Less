from Board import Board
from Player import Player
from typing import List, override, Tuple
from Suggestion import Suggestion
from PlayerConn import PlayerConn
from ConnManager import ConnManager
from threading import Thread


class ClueGame(Thread):

    def __init__(self, players: List[Player]) -> None:
        self.board: Board = Board(players)
        self.players: List[Player] = players
        self.conn_manager: ConnManager = ConnManager()
        self.up_next: int = 0
        self.unsolved: bool = True

    @override
    def run(self):
        while self.unsolved:
            self.play_turn()

    def play_turn(self) -> None:
        conn: PlayerConn = self.conn_manager.get_by_id(self.players[self.up_next].id)
        
        # Send Player X Options:
        List[Tuple] = self.generate_movement_options()
        conn.give_options()

        # Receive Player X's Action: movement and suggestion
        sug: Suggestion = conn.get_player_action()

        # Evaluate
        
        # End game?
        

        # All players get updated state
        for pc in self.player_conns:
            pc.share_updates()

    # TODO: Generate the valid new position based off the player's current position.
    def generate_movement_options(self, loc: Tuple[int, int]) -> List[Tuple]:
        raise NotImplementedError()

