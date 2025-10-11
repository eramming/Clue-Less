from PlayerConn import PlayerConn
from typing import Dict, List
from Action import Action


class ConnManager:

    def __init__(self) -> None:
        self.player_conns: Dict[str, PlayerConn] = {}

    # TODO: Returns the number of players in the lobby that are ready to start
    def num_ready(self) -> int:
        raise NotImplementedError()
    
    def get_by_id(self, id: str) -> PlayerConn:
        return self.player_conns[id]
    
    def share_updates(self, ids: List[str], action: Action) -> None:
        for id in ids:
            self.player_conns[id].share_updates(action)