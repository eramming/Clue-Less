from Player import Player
from ClueGame import ClueGame
from ConnManager import ConnManager
import argparse
from argparse import Namespace, ArgumentParser
from typing import List
import time


class GameManager:

    def __init__(self, timeout: int) -> None:
        self.timeout_min = timeout
        self.players: List[Player] = []
        self.conn_manager: ConnManager = ConnManager()
        self.lobby()

    def start_game(self) -> None:
        players: List[Player] = [Player("red"), Player("blue"), Player("purple"),
                                 Player("green"), Player("white"), Player("orange")]
        game = ClueGame(players)
        print(game.board)

        game.start()
        game.join()
        


    def add_player(self) -> None:
        raise NotImplementedError()
    
    def remove_player(self) -> None:
        raise NotImplementedError()
    
    def destroy_party(self) -> None:
        raise NotImplementedError()
    
    def create_party(self) -> None:
        raise NotImplementedError()
    
    def lobby(self) -> None:
        t_start: float = time.time()
        while (time.time() - t_start) < (self.timeout_min * 60):
            if self.conn_manager.num_ready() == 6:
                self.start_game()
                t_start = time.time()
            else:
                time.sleep(5)


def main() -> None:
    parser: ArgumentParser = argparse.ArgumentParser(description='Clueless Digital Board Game')
    parser.add_argument('-to', '--timeout_min', default=6, type=int, help='Time until game shuts down')
    args: Namespace = parser.parse_args()

    gm = GameManager(args.timeout_min)
    gm.start_game()


if __name__ == "__main__":
    main()