"""Web server: serves the client, referees turns, evaluates encrypted shots.

It never receives a private key or a plaintext board. Do not log messages here.
"""

from __future__ import annotations

import argparse
import asyncio
import ipaddress
import json
import os
import secrets
import socket
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import WSMsgType, web

from .evaluator import EncryptedBoard
from .rules import CLASSIC, Game, RuleError

WEB = Path(__file__).parent / "web"
KEY_BITS = 3072
MAX_MESSAGE = 200 * 1024  # an encrypted 3072-bit board is about 155 KB
MAX_ROOMS = 500
MAX_ROOMS_EACH = 30  # per address: many players can share one
MAX_SOCKETS = 400
MAX_SOCKETS_EACH = 60
ENTER_SECONDS = 15  # to create, join or resume a game once connected
MESSAGE_BURST, MESSAGES_PER_SECOND = 80, 3  # far above any human game
ROOM_IDLE_SECONDS = 3600
ROOM_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CSP = "default-src 'self'; worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'"


def client_of(request: web.Request) -> str:
    """Whose limits a connection counts against. Kept in memory only.

    On a unix socket the peer is our own reverse proxy, which appends the
    visitor's address to X-Forwarded-For; earlier entries can be forged.
    """
    address = request.remote
    if not address:
        address = request.headers.get("X-Forwarded-For", "").rpartition(",")[2].strip()
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return "unknown"
    if ip.version == 6 and ip.ipv4_mapped is None:
        return str(ipaddress.ip_network((ip, 64), strict=False))  # one household
    return str(ip)


class Pace:
    """A token bucket: a burst of messages, then a steady rate."""

    def __init__(self):
        self.left, self.at = float(MESSAGE_BURST), time.monotonic()

    def allows(self) -> bool:
        now = time.monotonic()
        self.left = min(MESSAGE_BURST, self.left + (now - self.at) * MESSAGES_PER_SECOND) - 1
        self.at = now
        return self.left >= 0


class Room:
    def __init__(self, code: str, rule: str, creator: str):
        self.code = code
        self.creator = creator
        self.game = Game(rule)
        self.tokens: list[str] = []
        self.sockets: list[web.WebSocketResponse | None] = [None, None]
        self.boards: list[EncryptedBoard | None] = [None, None]
        self.request: dict | None = None  # evaluated shot awaiting its owner
        self.touched = time.monotonic()

    def add_player(self) -> int:
        if len(self.tokens) == 2:
            raise RuleError("That game already has two players.")
        self.tokens.append(secrets.token_urlsafe(24))
        return len(self.tokens) - 1

    async def send(self, player: int, message: dict) -> None:
        socket = self.sockets[player]
        if socket is not None and not socket.closed:
            try:
                await socket.send_json(message)
            except ConnectionError:
                pass  # the player will get the current state when reconnecting

    async def broadcast(self) -> None:
        game = self.game
        started = all(self.boards)
        for player in range(2):
            other = self.sockets[1 - player]
            await self.send(player, {
                "type": "state",
                "you": player,
                "room": self.code,
                "rule": game.rule,
                "started": started,
                "ready": [board is not None for board in self.boards],
                "opponent": other is not None and not other.closed,
                "turn": game.turn,
                "pending": game.pending,
                "moves": game.moves,
                "winner": game.winner,
            })


class Server:
    def __init__(self, key_bits: int = KEY_BITS):
        self.key_bits = key_bits
        self.rooms: dict[str, Room] = {}
        self.connected: Counter[str] = Counter()

    def create_room(self, rule: str, creator: str) -> Room:
        now = time.monotonic()
        for code, room in list(self.rooms.items()):
            if now - room.touched > ROOM_IDLE_SECONDS:
                del self.rooms[code]
        if len(self.rooms) >= MAX_ROOMS:
            raise RuleError("The server is full. Try again later.")
        if sum(room.creator == creator for room in self.rooms.values()) >= MAX_ROOMS_EACH:
            raise RuleError("Too many games were started from your network. Try again later.")
        while (code := "".join(secrets.choice(ROOM_ALPHABET) for _ in range(6))) in self.rooms:
            pass
        room = Room(code, rule, creator)
        self.rooms[code] = room
        return room

    def enter(self, message: dict, creator: str) -> tuple[Room, int]:
        """Handle the first message: create, join or resume."""
        kind = message.get("type")
        if kind == "create":
            room = self.create_room(message.get("rule", CLASSIC), creator)
            return room, room.add_player()
        room = self.rooms.get(str(message.get("room", "")).strip().upper())
        if room is None:
            raise RuleError("No game with that code.")
        if kind == "join":
            return room, room.add_player()
        if kind == "resume":
            for player, token in enumerate(room.tokens):
                if secrets.compare_digest(token.encode(), str(message.get("token")).encode()):
                    return room, player
        raise RuleError("Could not enter that game.")

    async def play(self, room: Room, player: int, message: dict) -> None:
        kind = message.get("type")
        game = room.game
        if kind == "board":
            if room.boards[player] is not None:
                raise RuleError("Your board is already locked in.")
            try:
                n = int(message["n"], 16)
                cells = [int(c, 16) for c in message["cells"]]
            except (KeyError, TypeError, ValueError):
                raise RuleError("Malformed board.") from None
            room.boards[player] = await asyncio.to_thread(
                EncryptedBoard, n, cells, self.key_bits)
        elif kind == "fire":
            owner = 1 - player
            if not all(room.boards):
                raise RuleError("Both fleets must be ready first.")
            cell = message.get("cell")
            game.fire(player, cell)
            await room.broadcast()
            response = await asyncio.to_thread(
                room.boards[owner].evaluate, game.rule, cell, list(game.shots(player)))
            room.request = {"type": "decrypt", "shot": len(game.moves),
                            "cell": cell, "ciphertext": f"{response:x}"}
            await room.send(owner, room.request)
            return
        elif kind == "answer":
            if room.request is None or message.get("shot") != room.request["shot"]:
                raise RuleError("There is no shot for you to answer.")
            game.answer(player, message.get("result"))
            room.request = None
        else:
            raise RuleError("Unknown message.")
        await room.broadcast()

    async def websocket(self, request: web.Request) -> web.WebSocketResponse:
        origin = request.headers.get("Origin")
        if origin is not None and urlsplit(origin).netloc != request.host:
            raise web.HTTPForbidden(text="Wrong origin.")  # another site's page
        client = client_of(request)
        if self.connected.total() >= MAX_SOCKETS or self.connected[client] >= MAX_SOCKETS_EACH:
            raise web.HTTPServiceUnavailable(text="Too many connections.")
        self.connected[client] += 1
        try:
            return await self.converse(request, client)
        finally:
            self.connected[client] -= 1
            if not self.connected[client]:
                del self.connected[client]

    async def converse(self, request: web.Request, client: str) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(max_msg_size=MAX_MESSAGE, heartbeat=25)
        await ws.prepare(request)
        room: Room | None = None
        player = -1
        pace = Pace()
        deadline = time.monotonic() + ENTER_SECONDS
        try:
            while True:
                wait = None if room is not None else max(0.0, deadline - time.monotonic())
                try:
                    raw = await ws.receive(timeout=wait)
                except asyncio.TimeoutError:
                    await ws.close(code=4001, message=b"no game entered")
                    break
                if raw.type != WSMsgType.TEXT:
                    break
                if not pace.allows():
                    await ws.close(code=4002, message=b"too many messages")
                    break
                try:
                    message = json.loads(raw.data)
                    if not isinstance(message, dict):
                        raise RuleError("Malformed message.")
                    if room is not None:
                        room.touched = time.monotonic()
                        await self.play(room, player, message)
                        continue
                    room, player = self.enter(message, client)
                    room.touched = time.monotonic()
                    previous, room.sockets[player] = room.sockets[player], ws
                    if previous is not None and not previous.closed:
                        await previous.close(code=4000, message=b"opened elsewhere")
                    await ws.send_json({"type": "entered", "room": room.code,
                                        "token": room.tokens[player]})
                    await room.broadcast()
                    if room.request is not None and player == 1 - room.game.turn:
                        await ws.send_json(room.request)
                except ValueError as error:  # RuleError and bad JSON included
                    text = "Malformed message." if isinstance(error, json.JSONDecodeError) else str(error)
                    await ws.send_json({"type": "error", "message": text, "entered": room is not None})
        except ConnectionError:
            pass
        finally:
            if room is not None and room.sockets[player] is ws:
                room.sockets[player] = None
                await room.broadcast()
        return ws


async def security_headers(_request: web.Request, response: web.StreamResponse) -> None:
    """On every answer, errors included."""
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Server"] = "Battleship"  # not the versions


def create_app(key_bits: int = KEY_BITS) -> web.Application:
    async def index(_request):
        return web.FileResponse(WEB / "index.html")

    app = web.Application()
    app.on_response_prepare.append(security_headers)
    app.router.add_get("/", index)
    app.router.add_get("/ws", Server(key_bits).websocket)
    app.router.add_static("/", WEB)
    return app


def inherited_socket() -> socket.socket | None:
    """The listening socket systemd hands over."""
    if os.environ.get("LISTEN_PID") != str(os.getpid()) or os.environ.get("LISTEN_FDS") != "1":
        return None
    return socket.socket(fileno=3)


def main() -> None:
    parser = argparse.ArgumentParser(description="Homomorphic Battleship server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    listening = inherited_socket()
    where = {"sock": listening} if listening else {"host": args.host, "port": args.port}
    web.run_app(create_app(), access_log=None, **where)
