import { SHIP_LENGTHS, SIZE, cellName, randomFleet, shipCells, validateFleet } from './fleet.js';
import { decodeResponse, encodeFleet } from './codec.js';
import { generateKey } from './paillier.js';
import { decryptOne, encryptAll } from './pool.js';
import { playResult } from './sound.js';

const $ = (id) => document.getElementById(id);
const STORE = 'battleship';

// The private key and fleet stay in this tab (sessionStorage survives a reload).
let session = JSON.parse(sessionStorage.getItem(STORE) || 'null');
const save = () => sessionStorage.setItem(STORE, JSON.stringify(session));

let socket = null;
let state = null;
let locking = false;
const answered = new Map(); // shot number -> result, so a resent shot is not redone

const draft = { fleet: SHIP_LENGTHS.map(() => null), selected: 0, horizontal: true, hover: null };

// ---------- connection ----------

function connect(first) {
  notice('');
  const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
  socket = ws;
  ws.onopen = () => ws.send(JSON.stringify(first));
  ws.onmessage = ({ data }) => receive(JSON.parse(data));
  ws.onclose = ({ code }) => {
    if (socket !== ws) return;
    socket = null;
    if (code === 4000) return notice('This game was opened in another tab.');
    if (!session) return notice('Could not reach the server. Try again.');
    notice('Connection lost. Reconnecting…');
    setTimeout(resume, 1500);
  };
}

const resume = () => connect({ type: 'resume', room: session.room, token: session.token });

function send(message) {
  if (socket?.readyState !== WebSocket.OPEN) return notice('Not connected yet. Try again in a moment.');
  socket.send(JSON.stringify(message));
}

function receive(message) {
  if (message.type === 'entered') {
    session = { ...session, room: message.room, token: message.token };
    save();
    history.replaceState(null, '', `#${message.room}`);
  } else if (message.type === 'state') {
    const isNewShot = state && message.moves.length > state.moves.length; // not after a reload
    state = message;
    if (isNewShot) playResult(state.moves.at(-1)[2]);
    render();
  } else if (message.type === 'decrypt') {
    answer(message).catch((error) => notice(error.message));
  } else if (message.type === 'error') {
    if (!message.entered) leave(message.message);
    else notice(message.message);
  }
}

/** Decrypt the single evaluated ciphertext and send back one word. */
async function answer({ shot, ciphertext }) {
  if (!answered.has(shot)) {
    answered.set(shot, decodeResponse(await decryptOne(session.key, ciphertext), state.rule));
  }
  send({ type: 'answer', shot, result: answered.get(shot) });
}

function leave(message) {
  const old = socket;
  socket = null;
  old?.close();
  session = state = null;
  answered.clear();
  sessionStorage.removeItem(STORE);
  render();
  notice(message);
}

// ---------- placement ----------

async function lockIn() {
  validateFleet(draft.fleet);
  locking = true;
  $('progress').hidden = false;
  $('progress').removeAttribute('value');
  render();
  try {
    const key = await generateKey();
    const cells = await encryptAll(key.n, encodeFleet(draft.fleet, state.rule), (done) => { $('progress').value = done; });
    session = { ...session, key, fleet: draft.fleet };
    save();
    send({ type: 'board', n: key.n, cells });
  } finally {
    locking = false;
    $('progress').hidden = true;
    render();
  }
}

const occupied = (except) => new Set(draft.fleet.flatMap((ship, k) => (ship && k !== except ? ship : [])));

function preview() {
  if (draft.hover === null || draft.selected === null) return null;
  const length = SHIP_LENGTHS[draft.selected];
  const ship = shipCells(draft.hover, length, draft.horizontal);
  const used = occupied(draft.selected);
  if (ship && !ship.some((c) => used.has(c))) return { cells: ship, ok: true };
  return { cells: ship || [draft.hover], ok: false };
}

function placeAt(cell) {
  const placed = draft.fleet.findIndex((ship) => ship?.includes(cell));
  if (placed >= 0 && placed !== draft.selected) { // pick the ship up
    draft.horizontal = draft.fleet[placed][1] === draft.fleet[placed][0] + 1;
    draft.fleet[placed] = null;
    draft.selected = placed;
    return render();
  }
  if (draft.selected === null) return;
  draft.hover = cell;
  const spot = preview();
  if (!spot.ok) return notice('That ship does not fit there.');
  notice('');
  draft.fleet[draft.selected] = spot.cells;
  const next = draft.fleet.indexOf(null);
  draft.selected = next < 0 ? null : next;
  render();
}

// ---------- rendering ----------

function notice(text) {
  $('notice').textContent = text;
  $('notice').hidden = !text;
}

function buildGrid(root, onPick) {
  root.append(document.createElement('span'));
  for (let c = 1; c <= SIZE; c++) root.append(Object.assign(document.createElement('span'), { textContent: c }));
  const cells = [];
  for (let i = 0; i < SIZE * SIZE; i++) {
    if (i % SIZE === 0) root.append(Object.assign(document.createElement('span'), { textContent: cellName(i)[0] }));
    const button = Object.assign(document.createElement('button'), { type: 'button', className: 'cell', tabIndex: i ? -1 : 0 });
    button.addEventListener('click', () => onPick(i));
    button.addEventListener('focus', () => {
      cells.forEach((b) => { b.tabIndex = -1; });
      button.tabIndex = 0;
    });
    cells.push(button);
    root.append(button);
  }
  root.addEventListener('keydown', (event) => {
    const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -SIZE, ArrowDown: SIZE }[event.key];
    const from = cells.indexOf(event.target);
    if (!step || from < 0) return;
    event.preventDefault();
    const to = from + step;
    const sameRow = Math.floor(to / SIZE) === Math.floor(from / SIZE);
    if (to >= 0 && to < SIZE * SIZE && (Math.abs(step) === SIZE || sameRow)) cells[to].focus();
  });
  return cells;
}

const MARK = { MISS: '•', HIT: '×', SUNK: '×' };

function paint(cells, { ships = new Set(), shots = new Map(), pending = null, last = null, spot = null, active }) {
  cells.forEach((button, i) => {
    const result = shots.get(i);
    const names = ['cell'];
    if (ships.has(i)) names.push('ship');
    if (spot?.cells.includes(i)) names.push(spot.ok ? 'preview' : 'bad');
    if (result) names.push(result.toLowerCase());
    if (i === pending) names.push('pending');
    if (i === last) names.push('last');
    button.className = names.join(' ');
    button.textContent = MARK[result] || '';
    // aria-disabled keeps keyboard focus on the cell that was just fired at.
    button.setAttribute('aria-disabled', String(!active || Boolean(result)));
    button.setAttribute('aria-label', [cellName(i), ships.has(i) && 'ship', result?.toLowerCase()].filter(Boolean).join(', '));
  });
}

function statusText() {
  const { you, winner, ready, started, opponent, turn, pending } = state;
  if (winner !== null) return winner === you ? 'You win! The whole enemy fleet is hit.' : 'You lose. Your whole fleet has been hit.';
  if (locking) return 'Creating your key and encrypting your board…';
  if (!ready[you]) return 'Place your five ships.';
  if (!started) return opponent ? 'Board locked in. Your opponent is placing ships.' : 'Board locked in. Send the invite link to your opponent.';
  if (!opponent) return 'Your opponent is disconnected. The game will continue when they return.';
  if (pending !== null) return turn === you ? `Checking ${cellName(pending)} on the encrypted board…` : `Opponent fires at ${cellName(pending)}…`;
  const previous = state.moves.at(-1);
  const report = previous ? `${previous[0] === you ? 'You' : 'Opponent'} fired at ${cellName(previous[1])}: ${previous[2]}. ` : '';
  return report + (turn === you ? 'Your turn.' : 'Opponent’s turn.');
}

function score(player) {
  const mine = state.moves.filter(([who, , result]) => who === player && result !== 'MISS');
  const sunk = mine.filter(([, , result]) => result === 'SUNK').length;
  return `${mine.length} of 16 cells hit${state.rule === 'sunk' ? `, ${sunk} of 5 ships sunk` : ''}`;
}

function render() {
  $('lobby').hidden = Boolean(session);
  $('table').hidden = $('room').hidden = !state;
  if (!state) return;
  const { you, ready, started, turn, pending, moves, winner } = state;
  const placing = !ready[you];
  const fleet = placing ? draft.fleet : session.fleet;
  const shots = (player) => new Map(moves.filter(([who]) => who === player).map(([, cell, result]) => [cell, result]));
  const last = (player) => moves.findLast(([who]) => who === player)?.[1] ?? null;

  $('code').textContent = state.room;
  $('status').textContent = statusText();
  $('placing').hidden = !placing;
  $('attack').hidden = placing;
  $('again').hidden = winner === null;
  $('history').hidden = !moves.length;

  paint(own, {
    ships: new Set(fleet.flatMap((ship) => ship || [])),
    shots: shots(1 - you),
    pending: turn !== you ? pending : null,
    last: last(1 - you),
    spot: placing && !locking ? preview() : null,
    active: placing && !locking,
  });
  const myTurn = started && winner === null && turn === you && pending === null;
  $('attack').classList.toggle('active', myTurn);
  paint(enemy, { shots: shots(you), pending: turn === you ? pending : null, last: last(you), active: myTurn });
  $('ownscore').textContent = started ? score(1 - you) : '';
  $('enemyscore').textContent = started ? score(you) : '';

  $('ships').replaceChildren(...SHIP_LENGTHS.map((length, k) => {
    const button = Object.assign(document.createElement('button'), { type: 'button', disabled: locking });
    const bar = document.createElement('i');
    bar.style.width = `${length * 0.9}rem`;
    button.append(bar, `${length} cells${draft.fleet[k] ? ', placed' : ''}`);
    button.setAttribute('aria-pressed', String(draft.selected === k));
    button.addEventListener('click', () => {
      draft.selected = k;
      render();
      $('ships').children[k].focus();
    });
    return button;
  }));
  $('ready').disabled = locking || draft.fleet.includes(null);
  for (const id of ['rotate', 'random', 'clear']) $(id).disabled = locking;

  $('log').replaceChildren(...moves.map(([who, cell, result]) =>
    Object.assign(document.createElement('li'), { textContent: `${who === you ? 'You' : 'Opponent'} ${cellName(cell)} ${result}` })));
}

const canPlace = () => state && !state.ready[state.you] && !locking;
const own = buildGrid($('own'), (cell) => { if (canPlace()) placeAt(cell); });
const enemy = buildGrid($('enemy'), (cell) => {
  const { you, turn, pending, started, winner, moves } = state;
  if (!started || winner !== null || turn !== you || pending !== null) return;
  if (moves.some(([who, c]) => who === you && c === cell)) return notice('You already fired at that cell.');
  notice('');
  send({ type: 'fire', cell });
});

function hover(cell) {
  if (!canPlace() || draft.hover === cell) return;
  draft.hover = cell;
  render();
}
own.forEach((button, i) => {
  button.addEventListener('pointerenter', (event) => { if (event.pointerType === 'mouse') hover(i); });
  button.addEventListener('focus', () => { if (button.matches(':focus-visible')) hover(i); });
});
$('own').addEventListener('pointerleave', () => hover(null));

function rotate() {
  if (!canPlace()) return;
  draft.horizontal = !draft.horizontal;
  $('rotate').title = draft.horizontal ? 'Now horizontal' : 'Now vertical';
  render();
}
$('rotate').addEventListener('click', rotate);
document.addEventListener('keydown', (event) => {
  if (event.key.toLowerCase() === 'r' && !event.ctrlKey && !event.metaKey && !event.altKey) rotate();
});
$('random').addEventListener('click', () => { draft.fleet = randomFleet(); draft.selected = null; notice(''); render(); });
$('clear').addEventListener('click', () => { draft.fleet = SHIP_LENGTHS.map(() => null); draft.selected = 0; notice(''); render(); });
$('ready').addEventListener('click', () => lockIn().catch((error) => notice(error.message)));

$('create').addEventListener('submit', (event) => {
  event.preventDefault();
  connect({ type: 'create', rule: new FormData(event.target).get('rule') });
});
$('join').addEventListener('submit', (event) => {
  event.preventDefault();
  connect({ type: 'join', room: $('joincode').value });
});
$('copy').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(location.href);
    $('copy').textContent = 'Copied';
    setTimeout(() => { $('copy').textContent = 'Copy invite link'; }, 1500);
  } catch {
    notice(`Copy this link: ${location.href}`); // clipboard needs HTTPS or localhost
  }
});
$('again').addEventListener('click', () => {
  sessionStorage.removeItem(STORE);
  location.href = location.pathname;
});

$('joincode').value = location.hash.slice(1);
render();
if (session) resume();
