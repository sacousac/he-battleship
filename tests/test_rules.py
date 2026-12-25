import unittest

from battleship.rules import CLASSIC, SUNK_RULE, Game, RuleError


def shoot(game, player, cell, result):
    game.fire(player, cell)
    game.answer(1 - player, result)


class RulesTests(unittest.TestCase):
    def test_turns_alternate_after_hits_and_misses(self):
        game = Game()
        shoot(game, 0, 5, "HIT")
        self.assertEqual(game.turn, 1)
        shoot(game, 1, 5, "MISS")
        self.assertEqual(game.turn, 0)
        self.assertEqual(game.moves, [(0, 5, "HIT"), (1, 5, "MISS")])

    def test_invalid_and_repeated_guesses_do_not_consume_the_turn(self):
        game = Game()
        shoot(game, 0, 7, "HIT")
        shoot(game, 1, 7, "MISS")
        for bad in (-1, 100, "3", 3.0, True, None, 7):
            with self.subTest(guess=bad), self.assertRaises(RuleError):
                game.fire(0, bad)
        self.assertEqual((game.turn, game.pending, len(game.moves), game.hits(0)), (0, None, 2, 1))
        game.fire(0, 8)

    def test_only_the_right_player_can_fire_or_answer(self):
        game = Game()
        with self.assertRaises(RuleError):
            game.fire(1, 0)
        with self.assertRaises(RuleError):
            game.answer(1, "HIT")
        game.fire(0, 0)
        with self.assertRaises(RuleError):
            game.fire(0, 1)
        with self.assertRaises(RuleError):
            game.answer(0, "HIT")

    def test_classic_rule_never_accepts_sunk(self):
        game = Game(CLASSIC)
        game.fire(0, 0)
        for bad in ("SUNK", "7", None, 1):
            with self.assertRaises(RuleError):
                game.answer(1, bad)
        self.assertEqual(game.pending, 0)

    def test_sixteenth_hit_wins_immediately(self):
        for rule in (CLASSIC, SUNK_RULE):
            game = Game(rule)
            for cell in range(16):
                self.assertIsNone(game.winner)
                final = "SUNK" if rule == SUNK_RULE and cell == 15 else "HIT"
                shoot(game, 0, cell, final)
                if cell < 15:
                    shoot(game, 1, cell, "MISS")
            self.assertEqual(game.winner, 0)
            with self.assertRaises(RuleError):
                game.fire(1, 50)


if __name__ == "__main__":
    unittest.main()
