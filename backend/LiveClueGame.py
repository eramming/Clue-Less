from Board import Board
from BoardSpace import Passageway, RoomSpace
from Player import Player
from GameState import GameState, PlayerState
import random
from typing import List, override, Tuple, Union, Dict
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
        self.board: Board = Board()
        self.players: List[Player] = []
        self.conn_manager: ConnManager = ConnManager(self.get_game_state)
        self.unsolved: bool = True
        self.solution: Suggestion = self._generate_rand_soln()
        self.hands: Dict[str, List[Union[Room, Weapon, Suspects]]] = {}
        self.turn_indx: int = 0
        self.connecting_players: Dict[str, Player] = {}

    def _generate_rand_soln(self) -> Suggestion:
        """
        Randomly select one Room, one Weapon, and one Player (suspect)
        to form the game's hidden solution.
        """
        sol_room = random.choice(list(Room))
        sol_weapon = random.choice(list(Weapon))
        sol_suspect = random.choice(list(Suspects))
        self.solution = Suggestion(sol_weapon, sol_room, sol_suspect)
        LOG.info(f"🔐 Solution: Room={sol_room.value}, Weapon={sol_weapon.value}, Suspect={sol_suspect.value}")
        return self.solution

    @override
    def can_add_player(self, p: Player) -> bool:
        # TODO: Might want some guards against adding mid-game.
        if len(self.players) <= 5:
            self.connecting_players[p.id] = p
            LOG.info(f"Player eligible to be added: {p.name}. New player count = {len(self.players) + 1}")
            return True
        LOG.info(f"Cannot add player. Game already at max player count (6).")
        return False
        

    @override
    async def connect_player(self, p_id: str, ws: WebSocket) -> None:
        # TODO: Might want some guards against connecting mid-game.
        if p_id not in self.connecting_players:
            return
        self.conn_manager.connect_player(p_id, ws)
        
        p = self.connecting_players[p_id]

        self.players.append(p)
        self.board.randomize_new_player(p)
        await self._redeal_cards()
        await self.conn_manager.broadcast_new_player(self._get_player_by_id(p_id))
        LOG.info(f"Player {p_id} connected to game {self.game_id}")

    @override
    def get_players(self) -> List[Player]:
        return self.players
    
    def get_player_name(self, player_id: str) -> str:
        p = self._get_player_by_id(player_id)
        if p:
            return p.name
        return None
    
    def _get_player_by_id(self, p_id: str) -> Player:
        for p in self.players:
            if p.id == p_id:
                return p
        return None
    
    def get_hand(self, player_id: str) -> List:
        return self.hands[player_id]
    
    def increment_turn(self) -> None:
        self.turn_indx = (self.turn_indx + 1) % len(self.players)

    def remove_player(self, player_id: str) -> None:
        self.players = [p for p in self.players if p.id != player_id]
        self.board.remove_player(player_id)
        self.conn_manager.disconnect_player(player_id)
    
    @override
    def run(self):
        self.solution = self._generate_rand_soln()
        self._redeal_cards()
        while self.unsolved:
            self.play_turn(self.players[self.turn_indx])
            self.turn_indx = (self.turn_indx + 1) % len(self.players)
        winner = self.players[(self.turn_indx-1)%len(self.players)]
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


    async def broadcast_game_state(self) -> None:
        await self.conn_manager.broadcast_game_state()


    def get_game_state(self) -> GameState:
        player_states = []
        for p in self.players:
            r, c = self.board.p_locs[p.id]            
            player_states.append(PlayerState(p.id, p.name, r, c))
        return GameState(player_states, self.turn_indx)
    

    async def _redeal_cards(self) -> None:
        """
        Create a deck from all Rooms, Weapons, and Suspects (Players),
        excluding the solution cards, and deal evenly to all players.
        """
        all_rooms = [r for r in Room if r != self.solution.room]
        all_weapons = [w for w in Weapon if w != self.solution.weapon]
        all_suspects = [s for s in Suspects if s != self.solution.suspects]
        deck = all_rooms + all_weapons + all_suspects
        random.shuffle(deck)

        for p in self.players:
            p.clear_hand()
        for i, card in enumerate(deck):
            player = self.players[i % len(self.players)]
            player.cards.append(card)
        for player in self.players:
            await self.conn_manager.send_hand_privately(player, self.solution)

    def valid_moves(self, player_id: str) -> List[Tuple[int, int]]:
        return self.board.valid_moves(player_id)

    async def move_player(self, player_id: str, target_pos: Tuple[int, int]) -> bool:
        p: Player = self._get_player_by_id(player_id)
        was_moved: bool = self.board.move_player(p, target_pos)
        if was_moved:
            LOG.info(f"Player {player_id} moved to {target_pos}")
            await self.conn_manager.broadcast_movement(p, target_pos)
        return was_moved
    

            
    def make_suggestion(self, player_id: str, suspect: Suspects, weapon: Weapon) -> dict:
        """
        Make a suggestion. Player must be in a room.
        Returns dict with suggestion details and disprove results.
        """
        if player_id not in self.board.p_locs:
            return {"error": "Player not on board"}
        
        r, c = self.board.p_locs[player_id]
        is_room = self.board.is_room(r, c)
        if not is_room:
            return {"error": "You must be in a room to make a suggestion"}
        
        space: RoomSpace = self.board.board[r, c]
        current_room = space.room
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
        return self.players[self.turn_indx].id
    
    def is_players_turn(self, player_id: str) -> bool:
        if not self.players:
            return None
        return self.players[self.turn_indx].id == player_id
