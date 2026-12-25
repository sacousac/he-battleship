"""Public game state: turns, shots and the winner. Contains no board data."""

from __future__ import annotations

SHIP_LENGTHS = (5, 4, 3, 2, 2)
FLEET_CELLS = sum(SHIP_LENGTHS)
CELLS = 100

CLASSIC = "classic"  # HIT or MISS only, as the assignment requires
SUNK_RULE = "sunk"  # touché-coulé: also announces when a ship is sunk
RESULTS = {CLASSIC: ("MISS", "HIT"), SUNK_RULE: ("MISS", "HIT", "SUNK")}


class RuleError(ValueError):
    """An illegal move. The game state is unchanged."""


class Game:
    def __init__(self, rule: str = CLASSIC):
        if not isinstance(rule, str) or rule not in RESULTS:
            raise RuleError("Unknown rule.")
        self.rule = rule
        self.turn = 0
        self.winner: int | None = None
        self.pending: int | None = None  # cell awaiting the owner's answer
        self.moves: list[tuple[int, int, str]] = []  # (player, cell, result)

    def shots(self, player: int) -> dict[int, str]:
        return {cell: result for who, cell, result in self.moves if who == player}

    def hits(self, player: int) -> int:
        return sum(result != "MISS" for result in self.shots(player).values())

    def fire(self, player: int, cell: int) -> None:
        """Accept a guess. The turn is only consumed once it is answered."""
        if self.winner is not None:
            raise RuleError("The game is over.")
        if player != self.turn:
            raise RuleError("It is not your turn.")
        if self.pending is not None:
            raise RuleError("The previous shot is still being resolved.")
        if type(cell) is not int or not 0 <= cell < CELLS:
            raise RuleError("That cell is outside the board.")
        if cell in self.shots(player):
            raise RuleError("You already fired at that cell.")
        self.pending = cell

    def answer(self, owner: int, result: str) -> None:
        """Record the board owner's decrypted result and pass the turn."""
        if self.pending is None or owner != 1 - self.turn:
            raise RuleError("There is no shot for you to answer.")
        if result not in RESULTS[self.rule]:
            raise RuleError("That result is not allowed by the rules.")
        self.moves.append((self.turn, self.pending, result))
        self.pending = None
        if self.hits(self.turn) == FLEET_CELLS:
            self.winner = self.turn
        else:
            self.turn = 1 - self.turn
