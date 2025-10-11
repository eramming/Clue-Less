from Action import Action

class PlayerConn:

    def __init__(self) -> None:
        pass
    
    # TODO: Returns the movement and suggestion of the player
    def get_player_action(self) -> Action:
        raise NotImplementedError()