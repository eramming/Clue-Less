from Board import Board
from Player import Player
import argparse
from argparse import Namespace, ArgumentParser
from typing import List


class GameManager:

    def __init__(self) -> None:
        pass

    def start_game(self, player_count: int) -> None:
        players: List[Player] = [Player("red"), Player("blue"), Player("purple"),
                                 Player("green"), Player("white"), Player("orange")]
        board: Board = Board(players)
        print(board)


    def add_player() -> None:
        raise NotImplementedError()




def main() -> None:
    parser: ArgumentParser = argparse.ArgumentParser(description='Clueless Digital Board Game')
    parser.add_argument('-p', '--player_count', default=6, type=int, help='Amount of players')
    args: Namespace = parser.parse_args()

    gm = GameManager()
    gm.start_game(args.player_count)


if __name__ == "__main__":
    main()