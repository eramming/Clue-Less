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
        
    def _randomize_weapons(self) -> Dict[Weapon, Tuple]:
        rooms: List = [(r, c) for r in range(self.board_height) \
                    for c in range(self.board_width) \
                    if self._is_room(r, c)]
        random.shuffle(rooms)
        for i, w in enumerate(Weapon):
            self.board[rooms[i][0], rooms[i][1]].weapon = w
            self.w_locs[w] = (rooms[i][0], rooms[i][1])
            
    def _is_hallway(self, r: int, c: int) -> bool:
        return (r % 2 == 0) != (c % 2 == 0)
    
    def _is_room(self, r: int, c: int) -> bool:
        return r % 2 == 0 and c % 2 == 0
    
    

    def __str__(self) -> str:
        return str(pd.DataFrame(self.board))
