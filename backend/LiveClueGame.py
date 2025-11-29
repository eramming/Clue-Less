from Board import Board
from BoardSpace import RoomSpace
from Player import Player
from GameState import GameState, PlayerState
import random
from typing import List, override, Tuple, Union, Dict, Set
from ClueGame import ClueGame
from Room import Room
from Weapon import Weapon
from Suspect import Suspect
from Suggestion import Suggestion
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
        self.turn_indx: int = 0
        self.connecting_players: Dict[str, Player] = {}
        self.curr_turn_actions_taken: Set[str] = set()
        self.pid_of_forced_move: str = None

    def _generate_rand_soln(self) -> Suggestion:
        """
        Randomly select one Room, one Weapon, and one Player (suspect)
        to form the game's hidden solution.
        """
        sol_room = random.choice(list(Room))
        sol_weapon = random.choice(list(Weapon))
        sol_suspect = random.choice(list(Suspect))
        self.solution = Suggestion(sol_weapon, sol_room, sol_suspect)
        LOG.info(f"🔐 Solution: Room={sol_room.value}, Weapon={sol_weapon.value}, Suspect={sol_suspect.value}")
        return self.solution

    @override
    def can_add_player(self, p: Player) -> bool:
        # TODO: Might want some guards against adding mid-game.
        if len(self.players) <= 5:
            self.connecting_players[p.id] = p
            LOG.info(f"Player eligible to be added: {p.name} playing as {p.character.value}. "
                     f"New player count = {len(self.players) + 1}")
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
    
    def get_player_by_character(self, sus: Suspect) -> Player:
        for p in self.players:
            if p.character == sus:
                return p
        return None
    
    def available_characters(self) -> List[str]:
        return list(set([s.value for s in Suspect]) - {p.character.value for p in self.players})
    
    async def increment_turn(self) -> None:
        self.curr_turn_actions_taken = set()
        if self.pid_of_forced_move == self.players[self.turn_indx].id:
            self.pid_of_forced_move = None
        self.turn_indx = (self.turn_indx + 1) % len(self.players)
        while self.players[self.turn_indx].is_disqualified:
            self.turn_indx = (self.turn_indx + 1) % len(self.players)
        player_up: Player = self.players[self.turn_indx]
        await self.conn_manager.broadcast_new_turn(player_up, self.players)
        LOG.info(f"Turn advanced to {player_up.name}")
        

    async def remove_player(self, player_id: str) -> None:
        self.players = [p for p in self.players if p.id != player_id]
        self.board.remove_player(player_id)
        await self.conn_manager.disconnect_player(player_id)
        await self.conn_manager.broadcast_game_state()

    async def broadcast_game_state(self) -> None:
        await self.conn_manager.broadcast_game_state()

    def get_game_state(self) -> GameState:
        player_states = []
        for p in self.players:
            r, c = self.board.p_locs[p.id]            
            player_states.append(PlayerState(p.id, p.name, r, c))
        return GameState(player_states, self.get_current_turn_id())

    async def _redeal_cards(self) -> None:
        """
        Create a deck from all Rooms, Weapons, and Suspects (Players),
        excluding the solution cards, and deal evenly to all players.
        """
        all_rooms = [r for r in Room if r != self.solution.room]
        all_weapons = [w for w in Weapon if w != self.solution.weapon]
        all_suspects = [s for s in Suspect if s != self.solution.suspect]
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
        if any(action in self.curr_turn_actions_taken for action in ["move", "suggest"]):
            return []
        return self.board.valid_moves(player_id)

    async def move_player(self, player_id: str, target_pos: Tuple[int, int]) -> bool:
        if any(action in self.curr_turn_actions_taken for action in ["move", "suggest"]):
            return False
        p: Player = self._get_player_by_id(player_id)
        was_moved: bool = self.board.move_player(p, target_pos)
        if was_moved:
            LOG.info(f"Player {player_id} moved to {target_pos}")
            self.curr_turn_actions_taken.add("move")
            await self.conn_manager.broadcast_movement(p, target_pos)
            if not self.board.is_player_in_room(player_id):
                await self.increment_turn()
        return was_moved
    
    async def make_suggestion(self, player_id: str, suspect: Suspect, weapon: Weapon) -> None:
        """
        Make a suggestion. Player must be in a room.
        Returns dict with suggestion details and disprove results.
        """
        r, c = self.board.p_locs[player_id]
        if not self.board.is_room(r, c):
            await self.conn_manager.send_private_message(
                player_id, {"suggest_error": "You must be in a room to make a suggestion"}
            )
            return
        if "suggest" in self.curr_turn_actions_taken:
            return
        elif "move" not in self.curr_turn_actions_taken and self.pid_of_forced_move != self.players[self.turn_indx].id:
            return
        
        space: RoomSpace = self.board.board[r, c]
        suggestion = Suggestion(weapon, space.room, suspect)
        p_name = self.get_player_name(player_id)
        await self.conn_manager.broadcast_suggestion(p_name, suggestion)
        self.curr_turn_actions_taken.add("suggest")

        await self.move_suggested_suspect((r, c), suspect)
        await self.disprove(player_id, suggestion)
        await self.broadcast_game_state()
    
    async def move_suggested_suspect(self, loc: Tuple[int, int], sus: Suspect) -> None:
        p = self.get_player_by_character(sus)
        if not p:
            return
        self.board.move_player_unchecked(p, loc)
        self.pid_of_forced_move = p.id
        r, c = loc
        await self.conn_manager.broadcast({
            "event": "game_notification",
            "message": f"👤 {p.name} was moved to the {self.board.get_space_name(r, c)}",
            "type": "suspect_moved"
        })
        await self.broadcast_game_state()
    
    async def disprove(self, suggester_id: str, suggestion: Suggestion) -> dict:
        """
        Try to disprove a suggestion by checking other players' hands.
        Starting with the player to the left, check if they have any matching cards.
        Returns dict with disprove info or None if no one can disprove.
        """
        if not self.players or suggester_id not in [p.id for p in self.players]:
            return {"disproved": False}
        
        # Find suggesting player's index
        suggesting_idx = next(i for i, p in enumerate(self.players) if p.id == suggester_id)
        
        # Check each player's hand, starting with the player to the left
        num_players = len(self.players)
        for offset in range(1, num_players):
            check_idx = (suggesting_idx + offset) % num_players
            player = self.players[check_idx]
            hand = player.cards
            
            # Check if they have any of the suggested cards
            matching_cards = []
            if suggestion.room in hand:
                matching_cards.append(("room", suggestion.room.value))
            if suggestion.weapon in hand:
                matching_cards.append(("weapon", suggestion.weapon.value))
            if suggestion.suspect in hand:
                matching_cards.append(("suspect", suggestion.suspect.value))
            
            if matching_cards:
                # This player can disprove - return first matching card
                card_type, card_value = matching_cards[0]
                await self.conn_manager.send_disproved_privately(suggester_id, card_type,
                                                           card_value, player.name)
                await self.conn_manager.broadcast_disproved(player.name)
                LOG.info(f"{player.name} disproves with {card_type}: {card_value}")
                return
        await self.conn_manager.broadcast_not_disproved()
        LOG.info("No one could disprove the suggestion")
    
    async def handle_accuse(self, p_id: str, accusation: Suggestion) -> None:
        pname: str = self.get_player_name(p_id)
        if accusation == self.solution:
            await self.conn_manager.broadcast_winner(pname, accusation)
            await self.end_game(pname)
            LOG.info(f"{pname} made a successful accusation")
        else:
            await self.conn_manager.broadcast_wrong_accusation(pname, accusation)
            self._get_player_by_id(p_id).set_disqualified()
            LOG.info(f"{pname} made an incorrect accusation. He/she is disqualified.")
            if all([p.is_disqualified for p in self.players]):
                await self.end_game("No one")
            else:
                await self.increment_turn()

    async def end_game(self, winner_name: str) -> None:
        for p in self.players:
            p.set_disqualified()
        await self.conn_manager.broadcast_end_game(winner_name, self.solution)
        LOG.info(f"Game is over. {winner_name} won!")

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
