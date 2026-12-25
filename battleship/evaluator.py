"""Homomorphic evaluation. Uses public keys and ciphertexts only.

Cell plaintexts (chosen and encrypted in the owner's browser):
  classic   0 = water, 1 = ship
  sunk      0 = water, 2^(8k) = part of ship k

A shot is answered with ONE ciphertext, a weighted sum of the encrypted cells.
  classic   weight 1 on the guessed cell, 0 elsewhere -> the cell's bit
  sunk      weight 1 on every cell fired at so far, including this one, and an
            extra 2^40 on the guessed cell. The plaintext is therefore

              [ guessed cell | hits on ship 4 | ... | hits on ship 0 ]
                bits 40+       8 bits each

            The owner reads which ship was touched and whether its hit counter
            has reached its length. The evaluator learns neither.
"""

from __future__ import annotations

from collections.abc import Iterable
from math import gcd
from secrets import randbelow

from phe import paillier

from .rules import CELLS, CLASSIC, SHIP_LENGTHS

SLOT_BITS = 8
CELL_SHIFT = SLOT_BITS * len(SHIP_LENGTHS)


def random_unit(n: int) -> int:
    """Uniformly sample from the invertible residues modulo n."""
    while True:
        r = randbelow(n - 1) + 1
        if gcd(r, n) == 1:
            return r


def shot_weights(rule: str, cell: int, earlier: Iterable[int]) -> list[int]:
    weights = [0] * CELLS
    if rule == CLASSIC:
        weights[cell] = 1
    else:
        for fired in earlier:
            weights[fired] = 1
        weights[cell] = (1 << CELL_SHIFT) + 1
    return weights


class EncryptedBoard:
    """One player's board, as the evaluator sees it."""

    def __init__(self, n: int, cells: list[int], key_bits: int):
        if n.bit_length() != key_bits or n % 2 == 0:
            raise ValueError(f"The public key must have {key_bits} bits.")
        if len(cells) != CELLS:
            raise ValueError(f"The board must have {CELLS} encrypted cells.")
        self.public_key = paillier.PaillierPublicKey(n)
        if any(not 0 < c < self.public_key.nsquare or gcd(c, n) != 1 for c in cells):
            raise ValueError("The board contains an invalid ciphertext.")
        self._cells = cells

    def evaluate(self, rule: str, cell: int, earlier: Iterable[int]) -> int:
        pk = self.public_key
        # Multiplying ciphertexts adds plaintexts; exponentiation scales them.
        total = 1
        for ciphertext, weight in zip(self._cells, shot_weights(rule, cell, earlier)):
            total = total * pow(ciphertext, weight, pk.nsquare) % pk.nsquare
        # Adding Enc(0) re-randomizes: the response matches no stored ciphertext.
        return total * pk.raw_encrypt(0, r_value=random_unit(pk.n)) % pk.nsquare
