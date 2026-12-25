// "Paw" for a hit, "ploof" for a miss, "coulé" for a sunk ship.

const context = new AudioContext();
const load = async (url) => context.decodeAudioData(await (await fetch(url)).arrayBuffer());
const sounds = { HIT: load('paw.mp3'), MISS: load('ploof.mp3'), SUNK: load('coule.mp3') };
Object.values(sounds).forEach((sound) => sound.catch(() => {})); // the game works without sound

// Browsers only allow sound after the player has interacted with the page.
for (const type of ['pointerup', 'keydown']) document.addEventListener(type, () => context.resume());

export async function playResult(result) {
  try {
    const buffer = await sounds[result];
    if (context.state !== 'running') return; // do not queue sounds for later
    const source = new AudioBufferSourceNode(context, { buffer });
    source.connect(context.destination);
    source.start();
  } catch { /* sound is optional */ }
}
