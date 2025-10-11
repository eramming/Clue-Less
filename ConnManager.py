from PlayerConn import PlayerConn
from typing import Dict


class ConnManager:

    def __init__(self) -> None:
        self.player_conns: Dict[str, PlayerConn] = {}

    # TODO: Returns the number of players in the lobby that are ready to start
    def num_ready() -> int:
        raise NotImplementedError()
    
    def get_by_id(self, id: str) -> PlayerConn:
        return self.player_conns[id]