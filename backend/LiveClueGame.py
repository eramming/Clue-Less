from Board import Board
from Player import Player
from typing import List, override, Tuple, Union
from ClueGame import ClueGame
from Room import Room
from Weapon import Weapon
from Suggestion import Suggestion
from Action import Action
from ConnManager import ConnManager
from fastapi import WebSocket
from logging import Logger, getLogger

LOG: Logger = getLogger(__name__)


class LiveClueGame(ClueGame):

    def __init__(self, game_id: str) -> None:
        super().__init__(game_id)
        self.board: Board = None
        self.players: List[Player] = []
        self.conn_manager: ConnManager = ConnManager()
        self.up_next: int = 0
        self.unsolved: bool = True
        self.solution: Suggestion = None

    @override
    def add_player(self, p: Player) -> None:
        # TODO: Might want some guards against adding mid-game.
        self.players.append(p)
        LOG.info(f"Added player {p.name}. Player count = {len(self.players)}")

    @override
    def connect_player(self, p_id: str, ws: WebSocket) -> None:
        # TODO: Might want some guards against connecting mid-game.
        self.conn_manager.connect_player(p_id, ws)
        LOG.info(f"Connected player {p_id}")

    @override
    def get_players(self) -> List[Player]:
        return self.players
    
    @override
    def run(self):
        self.board = Board(self.players)
        self.solution = self._generate_rand_soln()
        self._deal_cards()
        while self.unsolved:
            self.play_turn(self.players[self.up_next])
            self.up_next = (self.up_next + 1) % len(self.players)
        winner = self.players[(self.up_next-1)%len(self.players)]
        self.end_game(winner)

    @override
    def play_turn(self, player: Player) -> None:
        if player.is_disqualified:
            return
        # conn: PlayerConn = self.conn_manager.get_by_id(player.id)
        
        # Send Player X Options:
        options: List[Tuple] = self.generate_movement_options(player)
        self.conn_manager.give_movement_options(player.id, options)

        # Receive Player X's Action: movement and suggestion
        act: Action = self.conn_manager.get_player_action(player.id)

        # Update board
        self.update_board(player, act.new_loc)

        # Evaluate
        ev = self.disprove(act.suggestion)
        self.conn_manager.send_evidence(player.id, ev)

        # All players get updated state
        self.conn_manager.share_updates_with_others(player.id, act)
        
        # Ask player if they'd like to accuse
        accusation: Suggestion = self.conn_manager.get_accusation(player.id)
        if self.solution == accusation:
            self.unsolved = False
        else:
            player.set_disqualified()



    # Generate a random solution
    def _generate_rand_soln(self) -> Suggestion:
        raise NotImplementedError()
    
    # Assign 3 cards (room, weapon, player) to each player. These cards can't be the soln cards.
    def _deal_cards(self) -> None:
        raise NotImplementedError()

    # TODO: Generate the valid new position based off the player's current position.
    def generate_movement_options(self, player: Player) -> List[Tuple]:
        raise NotImplementedError()
    
    # TODO: Update the board with the player's new location.
    def update_board(self, player: Player, new_loc: Tuple[int, int]) -> None:
        raise NotImplementedError()
    
    # TODO: Starting with the cards in the hand of the player to the "left"
    # of this player, show a Room, Weapon, or Player that is held.
    # This essentially disproves the suggestion since the card cannot be in
    # the "solution" pile.
    def disprove(sug: Suggestion) -> Union[Room, Weapon, Player, None]:
        raise NotImplementedError()
    
    # TODO: End game. Tell players who won, and what the solution was.
    def end_game(self, winner: Player) -> None:
        raise NotImplementedError()

