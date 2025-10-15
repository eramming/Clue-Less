from Suggestion import Suggestion
from typing import Tuple


class Action:

    def __init__(self, sug: Suggestion, new_loc: Tuple[int, int]):
        self.suggestion = sug
        self.new_loc = new_loc