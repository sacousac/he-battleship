import json
import subprocess
from pathlib import Path

from phe import paillier

WEB_TESTS = Path(__file__).parent / "web"
TEST_KEY_BITS = 512  # tiny keys for tests ONLY; the game always uses 3072 bits
FLEET = [[0, 1, 2, 3, 4], [10, 20, 30, 40], [97, 98, 99], [5, 6], [55, 65]]


def make_key() -> dict:
    """A phe key pair, in the format the browser code stores."""
    pk, sk = paillier.generate_paillier_keypair(n_length=TEST_KEY_BITS)
    lam = (sk.p - 1) * (sk.q - 1)
    values = {"n": pk.n, "lambda": lam, "mu": pow(lam, -1, pk.n), "p": sk.p, "q": sk.q}
    return {name: f"{int(value):x}" for name, value in values.items()}


def browser(op: str, **data) -> list:
    """Run the browser's own encryption or decryption code under Node."""
    done = subprocess.run(["node", str(WEB_TESTS / "crypto_cli.mjs")], text=True,
                          input=json.dumps({"op": op, **data}), capture_output=True, check=True)
    return json.loads(done.stdout)


def plaintext_result(rule: str, fleet, cell: int, earlier) -> str:
    """The same shot, computed without any encryption."""
    for ship in fleet:
        if cell in ship:
            done = set(ship) <= {*earlier, cell}
            return "SUNK" if rule == "sunk" and done else "HIT"
    return "MISS"
