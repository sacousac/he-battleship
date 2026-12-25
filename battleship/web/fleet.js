// Fleet placement. Runs only in the owner's browser: the server never sees it.
// A cell is row * 10 + column; a fleet is one array of cells per ship.

export const SIZE = 10;
export const SHIP_LENGTHS = [5, 4, 3, 2, 2];

export const cellName = (cell) => 'ABCDEFGHIJ'[Math.floor(cell / SIZE)] + (cell % SIZE + 1);

/** Cells covered by a ship, or null if it would leave the board. */
export function shipCells(start, length, horizontal) {
  const offset = horizontal ? start % SIZE : Math.floor(start / SIZE);
  if (offset + length > SIZE) return null;
  return Array.from({ length }, (_, i) => start + i * (horizontal ? 1 : SIZE));
}

/** Throws unless the fleet is complete, straight, in bounds and not overlapping. */
export function validateFleet(fleet) {
  if (!Array.isArray(fleet) || fleet.length !== SHIP_LENGTHS.length) {
    throw new Error('The fleet needs exactly five ships.');
  }
  const used = new Set();
  fleet.forEach((ship, k) => {
    if (!Array.isArray(ship) || ship.length !== SHIP_LENGTHS[k]) {
      throw new Error(`Ship ${k + 1} must cover ${SHIP_LENGTHS[k]} cells.`);
    }
    if (ship.some((c) => !Number.isInteger(c) || c < 0 || c >= SIZE * SIZE)) {
      throw new Error('A ship is outside the board.');
    }
    const straight = [true, false].some((horizontal) => {
      const line = shipCells(ship[0], ship.length, horizontal);
      return line !== null && line.every((c, i) => c === ship[i]);
    });
    if (!straight) throw new Error('Ships must be straight and unbroken.');
    for (const cell of ship) {
      if (used.has(cell)) throw new Error('Ships must not overlap.');
      used.add(cell);
    }
  });
}

function randomBelow(limit) {
  const max = Math.floor(2 ** 32 / limit) * limit;
  const buffer = new Uint32Array(1);
  do crypto.getRandomValues(buffer); while (buffer[0] >= max);
  return buffer[0] % limit;
}

export function randomFleet() {
  const used = new Set();
  return SHIP_LENGTHS.map((length) => {
    for (;;) {
      const ship = shipCells(randomBelow(SIZE * SIZE), length, randomBelow(2) === 0);
      if (ship && !ship.some((c) => used.has(c))) {
        ship.forEach((c) => used.add(c));
        return ship;
      }
    }
  });
}
