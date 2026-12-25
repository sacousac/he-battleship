import random
import unittest

from battleship.evaluator import EncryptedBoard
from battleship.rules import CELLS, CLASSIC, SUNK_RULE
from tests.helpers import FLEET, TEST_KEY_BITS, browser, make_key, plaintext_result


class EvaluatorTests(unittest.TestCase):
    """The browser encrypts, Python evaluates, the browser decrypts."""

    @classmethod
    def setUpClass(cls):
        cls.key = make_key()
        cls.n = int(cls.key["n"], 16)
        cls.cells = {rule: [int(c, 16) for c in browser("encrypt", key=cls.key, rule=rule, fleet=FLEET)]
                     for rule in (CLASSIC, SUNK_RULE)}

    def board(self, rule):
        return EncryptedBoard(self.n, self.cells[rule], TEST_KEY_BITS)

    def test_encrypted_results_match_plaintext_on_every_cell(self):
        for rule in (CLASSIC, SUNK_RULE):
            board = self.board(rule)
            for seed in range(3):
                order = random.Random(seed).sample(range(CELLS), CELLS)
                expected = [plaintext_result(rule, FLEET, cell, order[:i]) for i, cell in enumerate(order)]
                responses = [f"{board.evaluate(rule, cell, order[:i]):x}" for i, cell in enumerate(order)]
                with self.subTest(rule=rule, seed=seed):
                    self.assertEqual(browser("decrypt", key=self.key, rule=rule, responses=responses), expected)
                    self.assertEqual(expected.count("SUNK"), 5 if rule == SUNK_RULE else 0)

    def test_responses_are_rerandomized(self):
        board = self.board(CLASSIC)
        first, second = board.evaluate(CLASSIC, 0, []), board.evaluate(CLASSIC, 0, [])
        self.assertNotEqual(first, second)
        self.assertNotIn(first, self.cells[CLASSIC])

    def test_equal_cells_have_different_ciphertexts(self):
        self.assertEqual(len(set(self.cells[CLASSIC])), CELLS)

    def test_bad_keys_and_boards_are_rejected(self):
        good = self.cells[CLASSIC]
        cases = {
            "short key": (self.n >> 1 | 1, good),
            "even key": (self.n - 1, good),
            "too few cells": (self.n, good[:-1]),
            "zero": (self.n, [0, *good[1:]]),
            "too large": (self.n, [self.n**2, *good[1:]]),
            "not a unit": (self.n, [self.n, *good[1:]]),
        }
        for name, (n, cells) in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                EncryptedBoard(n, cells, TEST_KEY_BITS)


if __name__ == "__main__":
    unittest.main()
