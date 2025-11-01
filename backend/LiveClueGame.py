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


    def move_player(self, player_id: str, direction: str) -> None:
        """Move a player on the board in the given direction (up/down/left/right)."""
        if not self.board or player_id not in self.board.p_locs:
            LOG.warning(f"Cannot move {player_id} - no board or invalid player.")
            return

        r, c = self.board.p_locs[player_id]
        LOG.info(f"Moving player {player_id} from ({r},{c}) {direction}")

        # Compute delta in row/col; rows are Y (down positive), cols are X (right positive)
        dr, dc = 0, 0
        if direction == "up":
            dr = -1
        elif direction == "down":
            dr = 1
        elif direction == "left":
            dc = -1
        elif direction == "right":
            dc = 1

        # Clamp to actual board dimensions
        max_r = getattr(self.board, 'board_height', 5) - 1
        max_c = getattr(self.board, 'board_width', 5) - 1
        nr = max(0, min(r + dr, max_r))
        nc = max(0, min(c + dc, max_c))

        # Use Board API to validate target cell exists and update occupancy
        moved = self.board.move_player(player_id, (nr, nc))
        if not moved:
            LOG.info(f"Move rejected for {player_id} to ({nr},{nc}) - invalid target")

    def get_players_with_positions(self) -> list[dict]:
        """Return a list of players and their current board positions."""
        players_info = []
        for p in self.players:
            if hasattr(self.board, "p_locs") and p.id in self.board.p_locs:
                r, c = self.board.p_locs[p.id]
            else:
                r, c = (0, 0)
            players_info.append({
                # ensure JSON-serializable id
                "id": str(p.id),
                "name": p.name,
                # x is column (c), y is row (r)
                "x": int(c),
                "y": int(r),
            })
        return players_info
    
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
        LOG.info(f"🔐 Solution chosen: {sol_room.name}, {sol_weapon.name}, {sol_suspect.name}")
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
            
    # Assign 3 cards (room, weapon, player) to each player. These cards can't be the soln cards.
    # def _deal_cards(self) -> None:
    #     raise NotImplementedError()

    # TODO: Generate the valid new position based off the player's current position.
    def generate_movement_options(self, player: Player) -> List[Tuple]:
        # Get player position from board tracking
        if not self.board or player.id not in self.board.p_locs:
            LOG.warning(f"Cannot get movement options for {player.id} - no board or position")
            return []
        
        current_position = self.board.p_locs[player.id]
        # Generate all possible moves (up, down, left, right)
        possible_moves = [
            (current_position[0] - 1, current_position[1]),  # Up
            (current_position[0] + 1, current_position[1]),  # Down
            (current_position[0], current_position[1] - 1),  # Left
            (current_position[0], current_position[1] + 1),  # Right
        ]
        # Filter out moves that are off the board
        valid_moves = [
            move for move in possible_moves
            if 0 <= move[0] < self.board.board_height and 0 <= move[1] < self.board.board_width
        ]
        return valid_moves
    

    # TODO: Starting with the cards in the hand of the player to the "left"
    # of this player, show a Room, Weapon, or Player that is held.
    # This essentially disproves the suggestion since the card cannot be in
    # the "solution" pile.
    # def disprove(sug: Suggestion) -> Union[Room, Weapon, Player, None]:
    #     raise NotImplementedError()
    
    # TODO: End game. Tell players who won, and what the solution was.
    # def end_game(self, winner: Player) -> None:
    #     raise NotImplementedError()

