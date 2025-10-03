from Board import Board
from Player import Player
import argparse
from argparse import Namespace, ArgumentParser
from typing import List


def start_game(player_count: int) -> None:
    players: List[Player] = [Player("red"), Player("blue"), Player("purple"),
                             Player("green"), Player("white"), Player("orange")]
    board: Board = Board(player_count)



def main() -> None:
    parser: ArgumentParser = argparse.ArgumentParser(description='Clueless Digital Board Game')
    parser.add_argument('-p', '--player_count', default=6, type=int, help='Amount of players')
    args: Namespace = parser.parse_args()

    start_game(args.player_count)


if __name__ == "__main__":
    main()