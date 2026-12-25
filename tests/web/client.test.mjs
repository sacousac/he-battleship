// Browser-side logic: fleet validation, random placement and response decoding.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { randomFleet, shipCells, validateFleet } from '../../battleship/web/fleet.js';
import { decodeResponse, encodeFleet } from '../../battleship/web/codec.js';

const FLEET = [[0, 1, 2, 3, 4], [10, 20, 30, 40], [97, 98, 99], [5, 6], [55, 65]];
const withShip = (k, ship) => FLEET.map((s, i) => (i === k ? ship : s));

test('accepts a legal fleet, including touching ships', () => validateFleet(FLEET));

test('rejects illegal fleets', () => {
  const bad = {
    'missing ship': FLEET.slice(1),
    'extra ship': [...FLEET, [80, 81]],
    'wrong length': withShip(3, [5, 6, 7]),
    'overlap': withShip(3, [4, 5]),
    'diagonal': withShip(3, [50, 61]),
    'gap': withShip(3, [50, 52]),
    'bent': withShip(2, [70, 71, 81]),
    'wraps to next row': withShip(3, [79, 80]),
    'below the board': withShip(3, [95, 105]),
    'negative': withShip(3, [-1, 0]),
    'repeated cell': withShip(3, [50, 50]),
    'not a number': withShip(3, ['50', '51']),
  };
  for (const [name, fleet] of Object.entries(bad)) assert.throws(() => validateFleet(fleet), undefined, name);
});

test('ships cannot leave the board', () => {
  assert.equal(shipCells(6, 5, true), null);
  assert.equal(shipCells(60, 5, false), null);
  assert.deepEqual(shipCells(5, 5, true), [5, 6, 7, 8, 9]);
  assert.deepEqual(shipCells(50, 5, false), [50, 60, 70, 80, 90]);
});

test('random fleets are always legal and cover 16 cells', () => {
  for (let i = 0; i < 1000; i++) {
    const fleet = randomFleet();
    validateFleet(fleet);
    assert.equal(encodeFleet(fleet, 'classic').filter((v) => v === 1n).length, 16);
  }
});

test('the owner refuses responses that would leak more than the rules allow', () => {
  for (const value of [2n, 1n << 40n, 12345n]) assert.throws(() => decodeResponse(value, 'classic'));
  const current = (v) => v << 40n;
  assert.throws(() => decodeResponse(current(3n), 'sunk'), undefined, 'two ships at once');
  assert.throws(() => decodeResponse(current(1n), 'sunk'), undefined, 'hit without a counter');
  assert.throws(() => decodeResponse(current(1n) + 6n, 'sunk'), undefined, 'six hits on a five-cell ship');
  assert.equal(decodeResponse(current(1n) + 4n, 'sunk'), 'HIT');
  assert.equal(decodeResponse(current(1n) + 5n, 'sunk'), 'SUNK');
  assert.equal(decodeResponse(5n, 'sunk'), 'MISS', 'missing after a ship was sunk');
});
