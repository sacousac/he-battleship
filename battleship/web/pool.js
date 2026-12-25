// Runs Paillier operations in Web Workers so the page stays responsive.

function ask(worker, message) {
  return new Promise((resolve, reject) => {
    worker.onmessage = ({ data }) => resolve(data);
    worker.onerror = () => reject(new Error('The encryption worker failed.'));
    worker.postMessage(message);
  });
}

const startWorker = () => new Worker(new URL('./worker.js', import.meta.url), { type: 'module' });

export async function encryptAll(n, values, onProgress) {
  const size = Math.max(1, Math.min(8, (navigator.hardwareConcurrency || 2) - 1));
  const workers = Array.from({ length: size }, startWorker);
  const out = Array(values.length);
  let next = 0;
  let done = 0;
  try {
    await Promise.all(workers.map(async (worker) => {
      while (next < values.length) {
        const i = next++;
        out[i] = await ask(worker, { op: 'encrypt', n, value: values[i] });
        onProgress(++done);
      }
    }));
  } finally {
    workers.forEach((w) => w.terminate());
  }
  return out;
}

export async function decryptOne(key, ciphertext) {
  const worker = startWorker();
  try {
    return await ask(worker, { op: 'decrypt', key, ciphertext });
  } finally {
    worker.terminate();
  }
}
