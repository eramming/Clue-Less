import numpy as np
from Room import Room
from BoardSpace import BoardSpace, RoomSpace, Passageway
from Player import Player
from Weapon import Weapon
from typing import Tuple, List, Dict
import pandas as pd
import random
from logging import getLogger

LOG = getLogger(__name__)

ROOMS_HEIGHT: int = 3
ROOMS_WIDTH: int = 3
HALLWAY_LENGTH: int = 1
ROOM_LOCS: dict = {
    (4, 2): Room.BALLROOM,
    (2, 2): Room.BILLIARD_ROOM,
    (4, 0): Room.CONSERVATORY,
    (2, 4): Room.DINING_ROOM,
    (0, 2): Room.HALL,
    (4, 4): Room.KITCHEN,
    (2, 0): Room.LIBRARY,
    (0, 4): Room.LOUNGE,
    (0, 0): Room.STUDY
}

class Board:
    def __init__(self) -> None:
        self.board_width: int = ROOMS_WIDTH + (ROOMS_WIDTH-1)*HALLWAY_LENGTH
        self.board_height: int = ROOMS_HEIGHT + (ROOMS_HEIGHT-1)*HALLWAY_LENGTH
        self.board: np.ndarray = self._create_board()
        self.p_locs: Dict[str, Tuple] = {}
        self.w_locs: Dict[Weapon, Tuple] = {}
        self.hallways: List[Tuple] = self._get_hallways()
        self._randomize_weapons()
    
    def _create_board(self) -> np.ndarray:
        brd: List[List[BoardSpace]] = []
        for r in range(self.board_height):
            row: List[BoardSpace] = []
            for c in range(self.board_width):
                if self.is_room(r, c):
                    row.append(RoomSpace(ROOM_LOCS[(r, c)]))
                elif self.is_hallway(r, c):
                    row.append(Passageway())
                else:
                    row.append(BoardSpace())
            brd.append(row)
        return np.array(brd, dtype=BoardSpace)

    def _get_hallways(self) -> List[Tuple[int, int]]:
        return [(r, c) for r in range(self.board_height)
                for c in range(self.board_width)
                if self.is_hallway(r, c)]
    
    def randomize_new_player(self, player: Player) -> None:
        """Place new player in a random unoccupied hallways."""
        occupied = set(self.p_locs.values())
        available = [pos for pos in self.hallways if pos not in occupied]
        if not available:
            LOG.error("No available hallways for new players!")
            return
        pos = available[random.randint(0, len(available) - 1)]
        hallway: Passageway = self.board[pos]
        hallway.set_player(player)
        self.p_locs[player.id] = pos
        
    def _randomize_weapons(self) -> Dict[Weapon, Tuple[int, int]]:
        rooms: List[Tuple[int, int]] = [(r, c) for r in range(self.board_height) \
                    for c in range(self.board_width) \
                    if self.is_room(r, c)]
        random.shuffle(rooms)
        for i, w in enumerate(Weapon):
            space = self.board[rooms[i][0], rooms[i][1]]
            if isinstance(space, RoomSpace):
                space.weapon = w
                self.w_locs[w] = (rooms[i][0], rooms[i][1])
        return self.w_locs
    
    def is_hallway(self, r: int, c: int) -> bool:
        return (r % 2 == 0) != (c % 2 == 0)
    
    def is_room(self, r: int, c: int) -> bool:
        return r % 2 == 0 and c % 2 == 0
    
    def is_player_in_room(self, p_id) -> bool:
        r, c = self.p_locs[p_id]
        return self.is_room(r, c)
    
    def remove_player(self, player_id: str) -> None:
        r, c = self.p_locs[player_id]
        space = self.board[r, c]
        self._remove_player_from_space(player_id, space)
        del self.p_locs[player_id]

    def _remove_player_from_space(self, p_id: str, space: BoardSpace) -> None:
        if isinstance(space, Passageway):
            space.player = None
        elif isinstance(space, RoomSpace):
            space.remove_player(p_id)

    def get_space_name(self, r: int, c: int) -> str:
        space: BoardSpace = self.board[r, c]
        if isinstance(space, Passageway):
            return "passageway"
        elif isinstance(space, RoomSpace):
            return space.room.value

    def valid_moves(self, player_id: str) -> List[Tuple[int, int]]:
        """
        Calculate valid moves for a player based on Clue-Less rules:
        - From room: can move to adjacent unblocked hallways OR secret passage
        - From hallway: MUST move to one of the two adjacent rooms
        - Track if player was moved by suggestion (can stay in room)
        """
        if player_id not in self.p_locs:
            return []
        
        r, c = self.p_locs[player_id]
        valid_moves = []
        
        if self.is_room(r, c):
            # From ROOM: can move to adjacent hallways (if not blocked) or secret passage
            # Check all 4 adjacent hallways
            for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nr, nc = r + dr, c + dc
                if 0 <= nr < self.board_height and 0 <= nc < self.board_width:
                    space = self.board[nr, nc]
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
        
        elif self.is_hallway(r, c):
            # From HALLWAY: MUST move to one of the two adjacent rooms
            # Hallways connect two rooms in one direction
            if r % 2 == 1:  # vertical hallway (connects rooms above and below)
                for dr in [-1, 1]:
                    nr = r + dr
                    if 0 <= nr < self.board_height:
                        valid_moves.append((nr, c))
            else:  # horizontal hallway (connects rooms left and right)
                for dc in [-1, 1]:
                    nc = c + dc
                    if 0 <= nc < self.board_width:
                        valid_moves.append((r, nc))
        
        return valid_moves
    
    def move_player_unchecked(self, player: Player, target_pos: Tuple[int, int]) -> None:
        old_r, old_c = self.p_locs[player.id]
        new_r, new_c = target_pos
        
        old_space = self.board[old_r, old_c]
        self._remove_player_from_space(player.id, old_space)
        
        new_space = self.board[new_r, new_c]
        if isinstance(new_space, Passageway):
            new_space.player = player
        elif isinstance(new_space, RoomSpace):
            new_space.add_player(player)
        
        self.p_locs[player.id] = (new_r, new_c)
        
        LOG.info(f"Moved player {player.name} from ({old_r},{old_c}) to ({new_r},{new_c})")
        

    def move_player(self, player: Player, target_pos: Tuple[int, int]) -> bool:
        """
        Move a player to target position if valid.
        Returns True if move succeeded, False otherwise.
        """
        p_id: str = player.id
        if p_id not in self.p_locs:
            LOG.warning(f"Cannot move player {p_id}: not on board")
            return False
        
        valid_moves = self.valid_moves(p_id)
        if target_pos not in valid_moves:
            LOG.warning(f"Invalid move for {p_id}: {target_pos} not in {valid_moves}")
            return False
        
        self.move_player_unchecked(player, target_pos)
        return True


    def __str__(self) -> str:
        return str(pd.DataFrame(self.board))
