// What each encrypted cell means, and how the owner reads a decrypted response.
// The matching weights are documented in battleship/evaluator.py.

import { SHIP_LENGTHS, SIZE } from './fleet.js';

const SLOT_BITS = 8n;
const CELL_SHIFT = SLOT_BITS * BigInt(SHIP_LENGTHS.length);
const shipCode = (k) => 1n << (SLOT_BITS * BigInt(k));

/** 100 plaintexts: 0/1 (classic), or 0/2^(8k) for ship k (sunk rule). */
export function encodeFleet(fleet, rule) {
  const cells = Array(SIZE * SIZE).fill(0n);
  fleet.forEach((ship, k) => ship.forEach((c) => { cells[c] = rule === 'sunk' ? shipCode(k) : 1n; }));
  return cells;
}

/** Turn a decrypted response into the only word that leaves this browser. */
export function decodeResponse(value, rule) {
  const invalid = () => new Error('The evaluator sent a response that breaks the protocol.');
  if (rule !== 'sunk') {
    if (value !== 0n && value !== 1n) throw invalid();
    return value === 1n ? 'HIT' : 'MISS';
  }
  const touched = value >> CELL_SHIFT;
  const counters = value & ((1n << CELL_SHIFT) - 1n);
  const hits = SHIP_LENGTHS.map((_, k) => Number((counters >> (SLOT_BITS * BigInt(k))) & 0xffn));
  if (hits.some((h, k) => h > SHIP_LENGTHS[k])) throw invalid();
  if (touched === 0n) return 'MISS';
  const ship = SHIP_LENGTHS.findIndex((_, k) => shipCode(k) === touched);
  if (ship < 0 || hits[ship] === 0) throw invalid();
  return hits[ship] === SHIP_LENGTHS[ship] ? 'SUNK' : 'HIT';
}
