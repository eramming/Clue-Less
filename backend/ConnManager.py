from Action import Action
from fastapi import WebSocket
from ConnHandler import ConnHandler
from Suggestion import Suggestion
from typing import List, Tuple, Union, Dict
from Room import Room
from Weapon import Weapon
from Player import Player


class ConnManager:

    def __init__(self) -> None:
        self.player_conns: Dict[str, ConnHandler] = {}

    # TODO: Returns the number of players in the lobby that are ready to start
    def num_ready(self) -> int:
        raise NotImplementedError()
    
    def get_by_id(self, id: str) -> ConnHandler:
        return self.player_conns[id]

    def connect_player(self, p_id: str, websocket: WebSocket) -> None:
        conn = ConnHandler(p_id, websocket, self.disconnect_player)
        conn.open_conn()
        self.player_conns[p_id] = conn 


    def disconnect_player(self, player_id: str) -> None:
        # TODO: add logic to display notice to disonnected player, if forced
        conn = self.player_conns.pop(player_id, None)
        conn.close()

    # -----------Broadcast--------------
    async def broadcast(self, message: dict):
        # TODO more logic here to log which players were not able to get the broadcast
        for conn in list(self.player_conns.values()):
            try:
                await conn.send(message)
            except Exception:
                pass
    
    # ----------Multicast----------
    def share_updates_with_others(self, originating_id: str, action: Action) -> None:
        payload: dict = action.__dict__
        for id, conn in list(self.player_conns.items()):
            if id != originating_id:
                conn.send(payload)

    
    # ----------Unicast----------
    # TODO: Returns the movement and suggestion of the player
    def get_player_action(self, p_id: str) -> Action:
        # Will likely involve reading from that ConnHandler's queue.
        raise NotImplementedError()
    
    def give_movement_options(self, p_id: str, options: List[Tuple]) -> None:
        raise NotImplementedError()
    
    def send_evidence(self, p_id: str, ev: Union[Room, Weapon, Player, None]) -> None:
        raise NotImplementedError()
    
    def get_accusation(self, p_id: str) -> Suggestion:
        raise NotImplementedError()
    
    # Leave an active game.
    def quit(self, p_id: str) -> None:
        raise NotImplementedError()
    
    # Leave a party
    def leave_party(self, p_id: str) -> None:
        raise NotImplementedError()