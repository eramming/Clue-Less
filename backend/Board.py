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
    def __init__(self, players: List[Player]) -> None:
        self.board_width: int = ROOMS_WIDTH + (ROOMS_WIDTH-1)*HALLWAY_LENGTH
        self.board_height: int = ROOMS_HEIGHT + (ROOMS_HEIGHT-1)*HALLWAY_LENGTH
        brd: List[List[BoardSpace]] = []
        for r in range(self.board_height):
            row: List[BoardSpace] = []
            for c in range(self.board_width):
                if self._is_room(r, c):
                    row.append(RoomSpace(ROOM_LOCS[(r, c)]))
                elif self._is_hallway(r, c):
                    row.append(Passageway())
                else:
                    row.append(None)
            brd.append(row)
        self.board: np.ndarray = np.array(brd, dtype=BoardSpace)

        self.p_locs: Dict[str, Tuple] = {}
        self.w_locs: Dict[Weapon, Tuple] = {}
        self._randomize_players(players)
        self._randomize_weapons()

    def move_player(self, player_id: str, new_loc: Tuple[int, int]) -> bool:
        """Attempt to move player to new_loc (r,c).
        Returns True if moved, False if invalid.
        """
        if player_id not in self.p_locs:
            return False
        nr, nc = new_loc
        # bounds check
        if not (0 <= nr < self.board_height and 0 <= nc < self.board_width):
            return False

        old_r, old_c = self.p_locs[player_id]
        old_space = self.board[old_r, old_c]
        new_space = self.board[nr, nc]
        if new_space is None:
            return False

        # Remove player from old space
        try:
            if isinstance(old_space, Passageway):
                old_space.player = None
            else:
                # RoomSpace
                if hasattr(old_space, 'players'):
                    old_space.players = [p for p in old_space.players if getattr(p, 'id', p) != player_id]
        except Exception:
            pass

        # Add player to new space
        try:
            # We don't have full Player object here; board uses p_locs mapping only
            if isinstance(new_space, Passageway):
                new_space.player = player_id
            else:
                if hasattr(new_space, 'players'):
                    # store id placeholder if full Player unknown
                    new_space.players.append(player_id)
        except Exception:
            pass

        # Update mapping
        self.p_locs[player_id] = (nr, nc)
        return True
    
    def _randomize_players(self, players: List[Player]) -> None:
        """Place players in random hallways."""
        hallways = [(r, c) for r in range(self.board_height)
                    for c in range(self.board_width)
                    if self._is_hallway(r, c)]
        random.shuffle(hallways)
        
        for i, p in enumerate(players):
            r, c = hallways[i]
            space = self.board[r, c]
            if isinstance(space, Passageway):
                space.player = p.id  # store player ID
            else:
                LOG.warning(f"Hallway at {r},{c} is not Passageway!")
            self.p_locs[p.id] = (r, c)
        
    def _randomize_weapons(self) -> None:
        """Place weapons randomly in rooms."""
        rooms = [(r, c) for r in range(self.board_height)
                 for c in range(self.board_width)
                 if self._is_room(r, c)]
        random.shuffle(rooms)

        for i, weapon in enumerate(Weapon):
            r, c = rooms[i]
            space = self.board[r, c]
            if isinstance(space, RoomSpace):
                space.weapon = weapon
                self.w_locs[weapon] = (r, c)
            else:
                LOG.warning(f"Room at {r},{c} is not RoomSpace!")
            
    def _is_hallway(self, r: int, c: int) -> bool:
        return (r % 2 == 0) != (c % 2 == 0)
    
    def _is_room(self, r: int, c: int) -> bool:
        return r % 2 == 0 and c % 2 == 0
    
    

    def __str__(self) -> str:
        return str(pd.DataFrame(self.board))
