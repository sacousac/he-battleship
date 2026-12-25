// Lets the Python tests run the real browser crypto code. Reads JSON on stdin.
import { readFileSync } from 'node:fs';
globalThis.self = globalThis; // the vendored bundle targets browsers
const { decrypt, encrypt } = await import('../../battleship/web/paillier.js');
const { decodeResponse, encodeFleet } = await import('../../battleship/web/codec.js');

const { op, key, rule, fleet, responses } = JSON.parse(readFileSync(0, 'utf8'));
const out = op === 'encrypt'
  ? encodeFleet(fleet, rule).map((value) => encrypt(key.n, value))
  : responses.map((c) => decodeResponse(decrypt(key, c), rule));
console.log(JSON.stringify(out));
