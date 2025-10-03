import numpy as np
from Room import Room
from BoardSpace import BoardSpace
from typing import Tuple, List

ROOMS_HEIGHT: int = 3
ROOMS_WIDTH: int = 3
HALLWAY_LENGTH: int = 1
ROOM_LOCS: dict = {
    Room.BALLROOM: (4, 2),
    Room.BILLIARD_ROOM: (2, 2),
    Room.CONSERVATORY: (4, 0),
    Room.DINING_ROOM: (2, 4),
    Room.HALL: (0, 2),
    Room.KITCHEN: (4, 4),
    Room.LIBRARY: (2, 0),
    Room.LOUNGE: (0, 4),
    Room.STUDY: (0, 0)
}
DEADSPOTS: List = [(1,1), (1, 3), (3, 1), (3, 3)]

class Board:
    def __init__(self, player_count: int) -> None:
        board_width: int = ROOMS_WIDTH + (ROOMS_WIDTH-1)*HALLWAY_LENGTH
        board_height: int = ROOMS_HEIGHT + (ROOMS_HEIGHT-1)*HALLWAY_LENGTH
        self.board: np.ndarray = np.array([[BoardSpace() for _ in range(board_width)] for _ in range(board_height)],
                                          dtype=BoardSpace)
        self._remove_invalid_spaces()
        self._assign_rooms()
        print(self)
        self._randomize_tokens(player_count)

    def _remove_invalid_spaces(self) -> None:
        for d in DEADSPOTS:
            self.board[d[0], d[1]] = None

    def _assign_rooms(self) -> None:
        for room in Room:
            loc: Tuple[int, int] = ROOM_LOCS[room]
            self.board[loc[0], loc[1]].room = room

    def _randomize_tokens(self, player_count: int) -> None:
        self._randomize_players()
        self._randomize_weapons()
    
    def _randomize_players(self) -> None:
        raise NotImplementedError()
    
    def _randomize_weapons(self) -> None:
        raise NotImplementedError()

    def __str__(self) -> str:
        formatter = {"object": lambda x: str(x)}
        return np.array2string(self.board, formatter=formatter)
