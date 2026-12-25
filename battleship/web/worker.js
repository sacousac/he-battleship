import { decrypt, encrypt } from './paillier.js';

onmessage = ({ data }) => {
  postMessage(data.op === 'encrypt' ? encrypt(data.n, data.value) : decrypt(data.key, data.ciphertext));
};
