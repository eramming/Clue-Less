from typing import List


class PlayerState:

    def __init__(self, p_id: str, p_name: str, r_loc: int, c_loc: int) -> None:
        self.p_id: str = p_id
        self.p_name: str = p_name
        self.r_loc: int = r_loc
        self.c_loc: int = c_loc


class GameState:

    def __init__(self, player_states: List[PlayerState], turn_indx: int) -> None:
        self.player_states: List[PlayerState] = player_states
        self.turn_indx: int = turn_indx



