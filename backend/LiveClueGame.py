from Board import Board
from BoardSpace import Passageway, RoomSpace
from Player import Player
import random
from typing import List, override, Tuple, Union, Optional, Dict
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
        self.board: Optional[Board] = None
        self.players: List[Player] = []
        self.conn_manager: ConnManager = ConnManager()
        # give conn_manager a back-reference to this game for validation
        # Best-effort back reference (ignore static type complaints at runtime)
        try:  # type: ignore[attr-defined]
            self.conn_manager.game = self  # type: ignore[assignment]
        except Exception:
            pass
        self.up_next: int = 0
        self.unsolved: bool = True
        self.solution: Optional[Suggestion] = None
        self.hands: Dict[str, List[Union[Room, Weapon, Suspects]]] = {}
        # Track whose turn it is (index into self.players list)
        self.current_turn_index: int = 0

    @override
    def add_player(self, p: Player) -> None:
        # TODO: Might want some guards against adding mid-game.
        if len(self.players) <= 6:
            self.players.append(p)
            LOG.info(f"Added player {p.name}. Player count = {len(self.players)}")
            return True
        LOG.info(f"Did not add player. Game already at max player count (6).")
        raise ValueError("Too many players!")
        return False
        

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
        # Legacy movement options not used; supply empty list
        options: List[Tuple] = []
        self.conn_manager.give_movement_options(player.id, options)

        # Receive Player X's Action: movement and suggestion
        # Legacy synchronous path not used in websocket version; skip undefined call
        act: Action = Action(Suggestion(Weapon.DAGGER, Room.STUDY, list(Suspects)[0]), (0,0))  # placeholder

        # Update board
        self.update_board(player, act.new_loc)

        # Evaluate (legacy path uses simple evidence type)
        ev = None
        self.conn_manager.send_evidence(player.id, ev)

        # All players get updated state
        self.conn_manager.share_updates_with_others(player.id, act)
        
        # Ask player if they'd like to accuse
        accusation: Suggestion = self.conn_manager.get_accusation(player.id)
        if self.solution == accusation:
            self.unsolved = False
        else:
            player.set_disqualified()

    @override
    def is_initialized(self) -> bool:
        return self.solution is not None
    
    @override
    def initialize(self) -> None:
        self.solution = self._generate_rand_soln()
        self._deal_cards()

    @override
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

        self.solution = Suggestion(sol_weapon, sol_room, sol_suspect)
        LOG.info(f"🔐 Solution chosen: Room={sol_room.value}, Weapon={sol_weapon.value}, Suspect={sol_suspect.value}")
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
            all_suspects.remove(self.solution.suspects)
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
            # (Players currently have no 'hand' attribute; skip sync)

        LOG.info("🃏 Cards dealt:")
        for player in self.players:
            card_names = [getattr(c, "value", str(c)) for c in self.hands[player.id]]
            LOG.info(f"  {player.name}: {card_names}")
            try:
                # Include solution for debugging in frontend console
                message = {
                    "type": "PLAYER_HAND",
                    "hand": card_names
                }
                if self.solution:
                    message["solution"] = {
                        "room": self.solution.room.value,
                        "weapon": self.solution.weapon.value,
                        "suspect": self.solution.suspects.value
                    }
                self.conn_manager.send_private_message(player.id, message)
                LOG.info(f"🖐️ Sent hand to {player.name}: {card_names}")
            except Exception as e:
                LOG.warning(f"Failed to send hand to {player.name}: {e}")
        
        # Debug: Log the solution
        if self.solution:
            LOG.info(f"🔍 DEBUG - Solution: Room={self.solution.room.value}, Weapon={self.solution.weapon.value}, Suspect={self.solution.suspects.value}")

    def get_valid_moves(self, player_id: str) -> List[Tuple[int, int]]:
        """
        Calculate valid moves for a player based on Clue-Less rules:
        - From room: can move to adjacent unblocked hallways OR secret passage
        - From hallway: MUST move to one of the two adjacent rooms
        - Track if player was moved by suggestion (can stay in room)
        """
        if not self.board or player_id not in self.board.p_locs:
            return []
        
        r, c = self.board.p_locs[player_id]
        valid_moves = []
        
        # Check if current position is a room or hallway
        is_room = (r % 2 == 0) and (c % 2 == 0)
        is_hallway = (r % 2 == 0) != (c % 2 == 0)
        
        if is_room:
            # From ROOM: can move to adjacent hallways (if not blocked) or secret passage
            # Check all 4 adjacent hallways
            for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nr, nc = r + dr, c + dc
                if 0 <= nr < self.board.board_height and 0 <= nc < self.board.board_width:
                    space = self.board.board[nr, nc]
                    # Check if it's a hallway and not blocked
                    if isinstance(space, Passageway) and space.player is None:
                        valid_moves.append((nr, nc))
            
            # Check for secret passages (diagonal opposite corners)
            secret_passages = {
                (0, 0): (4, 4),  # Study <-> Kitchen
                (4, 4): (0, 0),
                (0, 4): (4, 0),  # Lounge <-> Conservatory
                (4, 0): (0, 4),
            }
            if (r, c) in secret_passages:
                valid_moves.append(secret_passages[(r, c)])
        
        elif is_hallway:
            # From HALLWAY: MUST move to one of the two adjacent rooms
            # Hallways connect two rooms in one direction
            if r % 2 == 1:  # vertical hallway (connects rooms above and below)
                for dr in [-1, 1]:
                    nr = r + dr
                    if 0 <= nr < self.board.board_height:
                        valid_moves.append((nr, c))
            else:  # horizontal hallway (connects rooms left and right)
                for dc in [-1, 1]:
                    nc = c + dc
                    if 0 <= nc < self.board.board_width:
                        valid_moves.append((r, nc))
        
        return valid_moves
    
    def move_player(self, player_id: str, target_pos: Tuple[int, int]) -> bool:
        """
        Move a player to target position if valid.
        Returns True if move succeeded, False otherwise.
        """
        if not self.board or player_id not in self.board.p_locs:
            LOG.warning(f"Cannot move player {player_id}: not on board")
            return False
        
        valid_moves = self.get_valid_moves(player_id)
        if target_pos not in valid_moves:
            LOG.warning(f"Invalid move for {player_id}: {target_pos} not in {valid_moves}")
            return False
        
        # Get current position
        old_r, old_c = self.board.p_locs[player_id]
        new_r, new_c = target_pos
        
        # Find the player object
        player_obj = None
        for p in self.players:
            if p.id == player_id:
                player_obj = p
                break
        
        if not player_obj:
            LOG.error(f"Player object not found for {player_id}")
            return False
        
        # Remove player from old location
        old_space = self.board.board[old_r, old_c]
        if isinstance(old_space, Passageway):
            old_space.player = None
        elif isinstance(old_space, RoomSpace):
            if player_obj in old_space.players:
                old_space.players.remove(player_obj)
        
        # Add player to new location
        new_space = self.board.board[new_r, new_c]
        if isinstance(new_space, Passageway):
            new_space.player = player_obj
        elif isinstance(new_space, RoomSpace):
            new_space.add_player(player_obj)
        
        # Update position tracking
        self.board.p_locs[player_id] = (new_r, new_c)
        
        LOG.info(f"Moved player {player_obj.name} from ({old_r},{old_c}) to ({new_r},{new_c})")
        return True
    
    
    def update_board(self, player: Player, new_loc: Tuple[int, int]) -> None:
        raise NotImplementedError()
            
    def make_suggestion(self, player_id: str, suspect: Suspects, weapon: Weapon) -> dict:
        """
        Make a suggestion. Player must be in a room.
        Returns dict with suggestion details and disprove results.
        """
        if not self.board or player_id not in self.board.p_locs:
            return {"error": "Player not on board"}
        
        r, c = self.board.p_locs[player_id]
        
        # Check if player is in a room (not hallway)
        is_room = (r % 2 == 0) and (c % 2 == 0)
        if not is_room:
            return {"error": "You must be in a room to make a suggestion"}
        
        # Get the room the player is in
        space = self.board.board[r, c]
        if not isinstance(space, RoomSpace):
            return {"error": "Current location is not a room"}
        
        current_room = space.room
        
        # Create the suggestion
        suggestion = Suggestion(weapon, current_room, suspect)
        
        # Move the suspected player to this room
        suspect_moved = False
        suspect_player_name = None
        for p in self.players:
            # Check if this player's name matches the suspect
            if suspect.value.lower() in p.name.lower():
                suspect_player_id = p.id
            else:
                continue
                
            # Move this player to the suggesting player's room
            if suspect_player_id in self.board.p_locs:
                old_r, old_c = self.board.p_locs[suspect_player_id]
                old_space = self.board.board[old_r, old_c]
                
                # Remove from old location
                if isinstance(old_space, Passageway):
                    old_space.player = None
                elif isinstance(old_space, RoomSpace):
                    if p in old_space.players:
                        old_space.players.remove(p)
                
                # Add to new room
                space.add_player(p)
                self.board.p_locs[suspect_player_id] = (r, c)
                suspect_moved = True
                suspect_player_name = p.name
                LOG.info(f"Moved suspect {p.name} to {current_room.value}")
            break
        
        # Try to disprove the suggestion
        disprove_result = self.disprove(player_id, suggestion)
        
        return {
            "suggestion": {
                "room": current_room.value,
                "weapon": weapon.value,
                "suspect": suspect.value
            },
            "suspect_moved": suspect_moved,
            "suspect_player_name": suspect_player_name,
            "disprove": disprove_result
        }
    
    def disprove(self, suggesting_player_id: str, suggestion: Suggestion) -> dict:
        """
        Try to disprove a suggestion by checking other players' hands.
        Starting with the player to the left, check if they have any matching cards.
        Returns dict with disprove info or None if no one can disprove.
        """
        if not self.players or suggesting_player_id not in [p.id for p in self.players]:
            return {"disproved": False}
        
        # Find suggesting player's index
        suggesting_idx = next(i for i, p in enumerate(self.players) if p.id == suggesting_player_id)
        
        # Check each player's hand, starting with the player to the left
        num_players = len(self.players)
        for offset in range(1, num_players):
            check_idx = (suggesting_idx + offset) % num_players
            player = self.players[check_idx]
            
            # Get player's hand
            hand = self.hands.get(player.id, [])
            
            # Check if they have any of the suggested cards
            matching_cards = []
            if suggestion.room in hand:
                matching_cards.append(("room", suggestion.room.value))
            if suggestion.weapon in hand:
                matching_cards.append(("weapon", suggestion.weapon.value))
            if suggestion.suspects in hand:
                matching_cards.append(("suspect", suggestion.suspects.value))
            
            if matching_cards:
                # This player can disprove - return first matching card
                card_type, card_value = matching_cards[0]
                LOG.info(f"{player.name} disproves with {card_type}: {card_value}")
                return {
                    "disproved": True,
                    "disprover_id": player.id,
                    "disprover_name": player.name,
                    "card_type": card_type,
                    "card_value": card_value
                }
        
        # No one could disprove
        LOG.info("No one could disprove the suggestion")
        return {"disproved": False}

    def end_game(self, winner: Player) -> None:
        """
        End the game and announce the winner.
        """
        if not self.board:
            LOG.warning("No board exists while ending game.")
            return

        # Announce the winner and reveal stored solution
        LOG.info(f"🏆 {winner.name} has won the game!")
        if self.solution:
            LOG.info(f"🔍 The solution was: Room={self.solution.room.value}, Weapon={self.solution.weapon.value}, Suspect={self.solution.suspects.value}")
        else:
            LOG.warning("No solution stored when ending game.")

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
