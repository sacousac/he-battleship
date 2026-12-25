# Encrypted Battleship

Two-player 10×10 Battleship in the browser. Each board is encrypted with Paillier
before it leaves its owner's browser. A Python server evaluates every shot on the
ciphertexts, without a key that could decrypt them.

**Play online: <https://battleship.lantenne.io>** (no account needed), or run it on your
own computer as below.

Homework for *Homomorphic Encryption: Theory & Practice* (FCSE Skopje, 2026).

## Run

Needs Python 3.10+ and a recent desktop or mobile browser. Clone this repository, or
download it as a zip and unpack it, then open a terminal in its folder:

```sh
uv run python -m battleship
```

`uv.lock` fixes the exact version of every package. Or without uv:

```sh
python3 -m venv .venv
.venv/bin/pip install aiohttp==3.14.5 gmpy2==2.3.2 phe==1.5.0
.venv/bin/python -m battleship
```

On Windows, use `py -m venv .venv` and `.venv\Scripts\` in place of `.venv/bin/`.

Open <http://127.0.0.1:8000>, create a game, then open the invite link in a second
window. Creating a key and encrypting a board takes several seconds.

## Test

The tests also need Node.js 20+, because they run the real browser code.
There are no npm packages to install.

```sh
uv run python -m unittest discover    # or .venv/bin/python -m unittest discover
```

They cover valid and invalid fleets, hits and misses, repeated and out-of-bounds
guesses, turns, the winning condition, reconnection, and which messages each player
receives. `tests/test_evaluator.py` encrypts with the browser code, evaluates in
Python, decrypts with the browser code, and compares all 100 cells with the plaintext
answer under both rules. Tests use 512-bit keys for speed; the game uses 3072.

## Rules

- Fleet: 5, 4, 3, 2 and 2 cells, straight, in bounds, no overlap. Touching is allowed.
- Players alternate after every valid shot, hit or miss. Invalid or repeated shots are
  refused and do not use up the turn. The first player to hit all 16 cells wins.
- **Hit or miss** is the default and reveals only what the assignment permits.
- **Hit, sunk or miss** (touché-coulé) is an optional house rule. It deliberately
  reveals more: that a shot completed a ship.

## Protocol

1. Each browser creates its own 3072-bit Paillier key pair, encrypts its 100 cells and
   sends the public key and ciphertexts to the server.
2. The shooter sends a coordinate. The server checks the turn and the coordinate, then
   combines the target board's ciphertexts into **one** response ciphertext.
3. The board owner's browser decrypts that response and sends back one word.
4. The server records the word, checks for 16 hits and passes the turn.

| | Owner | Opponent | Server (evaluator) |
|---|---|---|---|
| Private key | creates and keeps it | never | never |
| Plaintext board | yes | never | never |
| 100 encrypted cells | creates them | never | stores them |
| Response ciphertext | decrypts it | never | computes it |
| Coordinates and results | yes | yes | yes |

### Homomorphic operations

Multiplying Paillier ciphertexts adds their plaintexts, and raising one to a public
constant multiplies its plaintext. The server uses both to compute a weighted sum
`Σ wᵢ·cellᵢ`, then adds a fresh `Enc(0)` so the response matches no stored ciphertext.

**Hit or miss.** Cells hold 0 or 1. The guessed cell has weight 1 and the others 0, so
the response decrypts to that cell's bit.

**Touché-coulé.** Finding a sunk ship means counting hits *per ship*, but the server
must not learn which ship a cell belongs to. So a cell of ship `k` holds `2^(8k)`,
which gives each ship its own 8-bit counter inside one number:

- Every cell already fired at, including this one, has weight 1. This adds up the hits
  on each ship.
- The guessed cell has an extra weight of `2^40`. This puts its own value above the
  five counters.

```
bits 40+: guessed cell | ship 4 hits | ship 3 | ship 2 | ship 1 | ship 0
```

If the top part is 0, the shot missed. Otherwise it names the ship, and the owner
answers SUNK when that ship's counter equals its length, or HIT if not. Counters never
exceed 5, so they cannot overflow. This also works when ships touch, and it still
takes one ciphertext and one decryption per shot. The opponent is not told the ship's
number, length or remaining cells.

The owner's browser refuses any decrypted value that does not have the expected form.

## Trust assumptions and limits

- **Honest but curious.** Everyone follows the protocol. A dishonest owner could lie
  about a result or encrypt an illegal fleet: fleet validation runs in the owner's
  browser because the server cannot see the board.
- **Who must be trusted.** The evaluator is trusted to compute the right cell and keep the
  score, but not with the boards: it cannot read them. Each owner is trusted to report the
  decrypted result honestly.
- **Collusion.** The only key that opens a board is its owner's, who already knows that
  board. An evaluator colluding with the owner therefore learns nothing the owner could not
  simply tell it, and one colluding with the opponent has no key.
- **What encryption adds.** The owner already knows their board and sees where shots
  land. Encryption protects the board from the *server*, and the protocol keeps it
  from the opponent. The server and opponent together still have no decryption key.
- **The server supplies the web page.** A malicious server could serve altered code
  that steals keys, so players trust whoever hosts it for the code, though not for
  storing their board.
- **Local play is not a security boundary.** On one computer, anyone with access to it
  can inspect both browser windows.
- **Private data stays in the tab.** The key and fleet are kept in `sessionStorage` so
  that a reload does not lose the game. Closing the tab forfeits them.
- **Games live in memory.** Restarting the server ends them, and games idle for an hour
  can be removed.
- **Open to anyone.** No account is needed. The server refuses WebSockets opened by other
  sites and limits games, connections and message rate per address. Addresses are kept in
  memory only, for those limits.
- Use HTTPS outside your own computer. The server prints no game data to its logs.

## Example game

[`docs/transcript.txt`](docs/transcript.txt) is a complete game between two real
browsers with 3072-bit keys. The moves were scripted to keep it short. This is Alice's
view of Bob's board at the end, showing only what her shots revealed:

![Alice's record of her shots after winning](docs/winner.png)

## Code

| File | Purpose |
|---|---|
| `battleship/rules.py` | Turns, shots, winner |
| `battleship/evaluator.py` | Homomorphic evaluation with `phe` |
| `battleship/server.py` | Web server and game rooms |
| `battleship/web/fleet.js` | Fleet placement and validation |
| `battleship/web/codec.js` | Meaning of encrypted cells and responses |
| `battleship/web/paillier.js` | Key generation, encryption, decryption |
| `battleship/web/app.js` | User interface |
| `battleship/web/theme/` | Scenery and lettering, in the style of [l’Antenne](https://lantenne.io) |
| `battleship/web/sound.js` | Hit, miss and sunk sounds (`paw.mp3`, `ploof.mp3`, `coule.mp3`) |

The browser uses [paillier-bigint](https://github.com/juanelas/paillier-bigint) 3.4.3
(MIT), included in `battleship/web/vendor`. The lettering is
[Caveat](https://github.com/googlefonts/caveat) (SIL Open Font License), in
`battleship/web/theme`.
