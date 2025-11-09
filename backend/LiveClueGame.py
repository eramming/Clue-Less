from Board import Board
from Player import Player
import random
from typing import List, override, Tuple, Union
from ClueGame import ClueGame
from Room import Room
from Weapon import Weapon
from Suspects import Suspects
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
        # give conn_manager a back-reference to this game for validation
        try:
            self.conn_manager.game = self
        except Exception:
            pass
        self.up_next: int = 0
        self.unsolved: bool = True
        self.solution: Suggestion = None
        # Track whose turn it is (index into self.players list)
        self.current_turn_index: int = 0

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
    #def _generate_rand_soln(self) -> Suggestion:
   #     raise NotImplementedError()
    def _generate_rand_soln(self) -> Suggestion:
        """
        Randomly select one Room, one Weapon, and one Player (suspect)
        to form the game's hidden solution.
        """
        rooms = list(Room)            # all possible rooms from enum
        weapons = list(Weapon)        # all possible weapons from enum
        suspects = list(Suspects)       # all player objects

        if not suspects:
            raise RuntimeError("No players found to create a solution.")

        sol_room = random.choice(rooms)
        sol_weapon = random.choice(weapons)
        sol_suspect = random.choice(suspects)

        self.solution = Suggestion(sol_room, sol_weapon, sol_suspect)
        LOG.info(f"🔐 Solution chosen: {sol_room.value}, {sol_weapon.value}, {sol_suspect.value}")
        return self.solution


    def _deal_cards(self) -> None:
        """
        Create a deck from all Rooms, Weapons, and Suspects (Players),
        excluding the solution cards, and deal evenly to all players.
        """
        if not self.solution:
            raise RuntimeError("Cannot deal cards before generating the solution.")

        # Build card pool and remove the solution cards if present
        all_rooms = [r for r in Room]
        all_weapons = [w for w in Weapon]
        all_suspects = [s for s in Suspects]

        # Remove solution cards safely
        try:
            all_rooms.remove(self.solution.room)
        except Exception:
            pass
        try:
            all_weapons.remove(self.solution.weapon)
        except Exception:
            pass
        try:
            all_suspects.remove(self.solution.suspect)
        except Exception:
            pass

        # Combine and shuffle
        deck = all_rooms + all_weapons + all_suspects
        random.shuffle(deck)

        # Create hand storage
        self.hands = {p.id: [] for p in self.players}

        # Deal round-robin
        for i, card in enumerate(deck):
            player = self.players[i % len(self.players)]
            self.hands[player.id].append(card)

        # If Player has a .hand attribute, sync it
        for player in self.players:
            if hasattr(player, "hand"):
                player.hand = self.hands[player.id]

        LOG.info("🃏 Cards dealt:")
        for player in self.players:
            card_names = [getattr(c, "name", str(c)) for c in self.hands[player.id]]
            LOG.info(f"  {player.name}: {card_names}")
            try:
                self.conn_manager.send_private_message(
                    player.id,
                    {
                        "type": "PLAYER_HAND",
                        "hand": card_names
                    }
                )
                LOG.info(f"🖐️ Sent hand to {player.name}: {card_names}")
            except Exception as e:
                LOG.warning(f"Failed to send hand to {player.name}: {e}")

    # TODO: Generate the valid new position based off the player's current position.
    def generate_movement_options(self, player: Player) -> List[Tuple]:
        raise NotImplementedError()
    
    def update_board(self, player: Player, new_loc: Tuple[int, int]) -> None:
        raise NotImplementedError()
            
    # TODO: Starting with the cards in the hand of the player to the "left"
    # of this player, show a Room, Weapon, or Player that is held.
    # This essentially disproves the suggestion since the card cannot be in
    # the "solution" pile.
    def disprove(self, sug: Suggestion) -> Union[Room, Weapon, Suspects, None]:
        raise NotImplementedError()

    def end_game(self, winner: Player) -> None:
        """
        End the game and announce the winner.
        """
        if not self.board:
            LOG.warning("No board exists while ending game.")
            return

        # Reveal the solution
        solution = self.board.get_solution()
        if not solution:
            LOG.warning("No solution found while ending game.")
            return

        # Announce the winner
        LOG.info(f"🏆 {winner.name} has won the game!")
        LOG.info(f"🔍 The solution was: {solution.room.value}, {solution.weapon.value}, {solution.suspects.value}")

    # ---- Turn helpers for frontend ----
    def get_turn_order_ids(self) -> List[str]:
        """Return player IDs in current join order."""
        return [p.id for p in self.players]

    def get_current_turn_id(self) -> Union[str, None]:
        """Return the player id whose turn it is, or None if no players."""
        if not self.players:
            return None
        # keep index within bounds
        self.current_turn_index %= len(self.players)
        return self.players[self.current_turn_index].id
