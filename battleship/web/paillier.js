// Thin wrapper around the vendored paillier-bigint library.

import { PublicKey, PrivateKey, generateRandomKeys } from './vendor/paillier-bigint-3.4.3.min.js';

const KEY_BITS = 3072;
const hex = (x) => x.toString(16);
const big = (s) => BigInt('0x' + s);

/** Generate a key pair with g = n + 1, the form the Python `phe` evaluator uses. */
export async function generateKey() {
  const { publicKey, privateKey: sk } = await generateRandomKeys(KEY_BITS, true);
  return { n: hex(publicKey.n), lambda: hex(sk.lambda), mu: hex(sk.mu), p: hex(sk._p), q: hex(sk._q) };
}

export function encrypt(nHex, value) {
  const n = big(nHex);
  return hex(new PublicKey(n, n + 1n).encrypt(value));
}

export function decrypt(key, ciphertext) {
  const n = big(key.n);
  const sk = new PrivateKey(big(key.lambda), big(key.mu), new PublicKey(n, n + 1n), big(key.p), big(key.q));
  return sk.decrypt(big(ciphertext));
}
