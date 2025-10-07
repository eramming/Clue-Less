class ClueGame:
    def __init__(self):
        self.players = []
        self.turn_index = 0
        self.state = {"status": "waiting", "board": {}, "history": []}

    def add_player(self, name: str) -> str:
        player = {"id": f"player_{len(self.players)+1}", "name": name}
        self.players.append(player)
        if len(self.players) >= 3:
            self.state["status"] = "active"
        return player["id"]

    def make_move(self, player_id: str, move: dict):
        """Placeholder logic for game actions (move, suggest, accuse)."""
        action = move.get("action", "noop")
        self.state["history"].append({"player": player_id, "action": action})
        return {"message": f"{player_id} performed {action}", "state": self.state}
