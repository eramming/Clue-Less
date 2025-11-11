import numpy as np
from Room import Room
from BoardSpace import BoardSpace, RoomSpace, Passageway
from Player import Player
from Weapon import Weapon
from typing import Optional, Tuple, List, Dict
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
    def __init__(self, players: List[Player], existing_positions: Optional[Dict[str, Tuple[int, int]]] = None) -> None:
        self.board_width: int = ROOMS_WIDTH + (ROOMS_WIDTH-1)*HALLWAY_LENGTH
        self.board_height: int = ROOMS_HEIGHT + (ROOMS_HEIGHT-1)*HALLWAY_LENGTH
        self.board: np.ndarray = self._create_board()
        self.p_locs: Dict[str, Tuple] = {}
        self.w_locs: Dict[Weapon, Tuple] = {}
        self.hallways = self._get_hallways()
        
        # Only randomize positions for players that don't have a position
        new_players = [p for p in players if p.id not in self.p_locs]
        if new_players:
            self._randomize_new_players(new_players)
        
        self._randomize_weapons()
        
        # Set player objects in board spaces based on positions
        for player_id, (r, c) in self.p_locs.items():
            space = self.board[r, c]
            if isinstance(space, Passageway):
                # Find the player object
                for player in players:
                    if player.id == player_id:
                        space.set_player(player)
                        break
    
    def _create_board(self) -> np.ndarray:
        brd: List[List[BoardSpace]] = []
        for r in range(self.board_height):
            row: List[BoardSpace] = []
            for c in range(self.board_width):
                if self._is_room(r, c):
                    row.append(RoomSpace(ROOM_LOCS[(r, c)]))
                elif self._is_hallway(r, c):
                    row.append(Passageway())
                else:
                    row.append(BoardSpace())
            brd.append(row)
        return np.array(brd, dtype=BoardSpace)

    def _get_hallways(self) -> List[Tuple[int, int]]:
        return [(r, c) for r in range(self.board_height)
                for c in range(self.board_width)
                if self._is_hallway(r, c)]
    
    def _randomize_new_player(self, player: Player) -> None:
        """Place new players in random unoccupied hallways."""
        # Remove occupied positions
        occupied = set(self.p_locs.values())
        available = [pos for pos in self.hallways if pos not in occupied]
        
        if not available:
            LOG.error("No available hallways for new players!")
            return
            
        # Shuffle available positions
        random.shuffle(available)
        
        # Place new players
        for i, player in enumerate(players):
            if i >= len(available):
                LOG.error(f"No more available positions for player {player.name}")
                break
                
            r, c = available[i]
            space = self.board[r, c]
            if isinstance(space, Passageway):
                space.set_player(player)
                self.p_locs[player.id] = (r, c)
                LOG.info(f"Placed {player.name} at position ({r}, {c})")
            else:
                LOG.warning(f"Position {r},{c} is not a Passageway!")
        
    def _randomize_weapons(self) -> Dict[Weapon, Tuple[int, int]]:
        rooms: List[Tuple[int, int]] = [(r, c) for r in range(self.board_height) \
                    for c in range(self.board_width) \
                    if self._is_room(r, c)]
        random.shuffle(rooms)
        for i, w in enumerate(Weapon):
            space = self.board[rooms[i][0], rooms[i][1]]
            if isinstance(space, RoomSpace):
                space.weapon = w
                self.w_locs[w] = (rooms[i][0], rooms[i][1])
        return self.w_locs
    def _is_hallway(self, r: int, c: int) -> bool:
        return (r % 2 == 0) != (c % 2 == 0)
    
    def _is_room(self, r: int, c: int) -> bool:
        return r % 2 == 0 and c % 2 == 0
    
    

    def __str__(self) -> str:
        return str(pd.DataFrame(self.board))
