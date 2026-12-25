import json
import unittest
from unittest.mock import patch

from aiohttp import WSServerHandshakeError
from aiohttp.test_utils import TestClient, TestServer

from battleship import server
from battleship.server import create_app
from tests.helpers import FLEET, TEST_KEY_BITS, browser, make_key, plaintext_result

SHIP_CELLS = [cell for ship in FLEET for cell in ship]
WATER = [cell for cell in range(100) if cell not in SHIP_CELLS]


class Player:
    """A test client that records everything the server ever sends it."""

    def __init__(self, socket, key):
        self.socket, self.key, self.seen = socket, key, []

    async def send(self, **message):
        await self.socket.send_json(message)

    async def until(self, kind, check=lambda m: True):
        while True:
            message = await self.socket.receive_json(timeout=10)
            self.seen.append(message)
            if message["type"] == kind and check(message):
                return message


class ServerTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys = [make_key(), make_key()]
        cls.boards = {(rule, i): browser("encrypt", key=key, rule=rule, fleet=FLEET)
                      for rule in ("classic", "sunk") for i, key in enumerate(cls.keys)}

    async def asyncSetUp(self):
        self.client = TestClient(TestServer(create_app(TEST_KEY_BITS)))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def start(self, rule="classic"):
        alice = Player(await self.client.ws_connect("/ws"), self.keys[0])
        await alice.send(type="create", rule=rule)
        self.room = (await alice.until("entered"))
        bob = Player(await self.client.ws_connect("/ws"), self.keys[1])
        await bob.send(type="join", room=self.room["room"].lower())
        await bob.until("entered")
        for i, player in enumerate((alice, bob)):
            await player.send(type="board", n=player.key["n"], cells=self.boards[rule, i])
        for player in (alice, bob):
            await player.until("state", lambda m: m["started"])
        return alice, bob

    async def shot(self, shooter, owner, cell, result):
        await shooter.send(type="fire", cell=cell)
        request = await owner.until("decrypt")
        await owner.send(type="answer", shot=request["shot"], result=result)
        count = request["shot"] + 1
        await owner.until("state", lambda m: len(m["moves"]) == count)
        return request, await shooter.until("state", lambda m: len(m["moves"]) == count)

    async def test_full_game_and_information_boundary(self):
        for rule in ("classic", "sunk"):
            alice, bob = await self.start(rule)
            responses, expected = [], []
            for i, cell in enumerate(SHIP_CELLS):
                result = plaintext_result(rule, FLEET, cell, SHIP_CELLS[:i])
                request, state = await self.shot(alice, bob, cell, result)
                responses.append(request["ciphertext"])
                expected.append(result)
                if i < 15:
                    self.assertEqual((state["turn"], state["winner"]), (1, None))
                    await self.shot(bob, alice, WATER[i], "MISS")
            self.assertEqual(state["winner"], 0)
            # Bob's own browser code gets exactly the plaintext results.
            self.assertEqual(browser("decrypt", key=bob.key, rule=rule, responses=responses), expected)
            # Neither player is ever sent the opponent's key or stored ciphertexts,
            # and a guesser never receives the response to their own shot.
            for me, other in ((alice, bob), (bob, alice)):
                text = json.dumps(me.seen)
                self.assertNotIn(other.key["n"], text)
                for cell in self.boards[rule, 1 if me is alice else 0]:
                    self.assertNotIn(cell, text)
            self.assertFalse(any(r in json.dumps(alice.seen) for r in responses))

    async def test_illegal_shots_keep_the_turn(self):
        alice, bob = await self.start()
        await bob.send(type="fire", cell=1)
        self.assertIn("not your turn", (await bob.until("error"))["message"])
        for bad in (100, -1, "A1", True, None):
            await alice.send(type="fire", cell=bad)
            await alice.until("error")
        await self.shot(alice, bob, 0, "HIT")
        await self.shot(bob, alice, 0, "HIT")
        await alice.send(type="fire", cell=0)
        self.assertIn("already fired", (await alice.until("error"))["message"])
        _, state = await self.shot(alice, bob, 1, "HIT")
        self.assertEqual(len(state["moves"]), 3)

    async def test_owner_can_reconnect_and_finish_a_pending_shot(self):
        alice, bob = await self.start()
        token = next(m["token"] for m in bob.seen if m["type"] == "entered")
        await bob.socket.close()
        await alice.until("state", lambda m: not m["opponent"])
        await alice.send(type="fire", cell=0)
        await alice.until("state", lambda m: m["pending"] == 0)
        bob = Player(await self.client.ws_connect("/ws"), self.keys[1])
        await bob.send(type="resume", room=self.room["room"], token=token)
        request = await bob.until("decrypt")
        await bob.send(type="answer", shot=request["shot"], result="HIT")
        state = await alice.until("state", lambda m: len(m["moves"]) == 1)
        self.assertEqual(state["moves"], [[0, 0, "HIT"]])

    async def test_strangers_and_garbage_are_refused(self):
        alice, _ = await self.start()
        await alice.send(type="board", n="ff", cells=[])
        self.assertIn("already locked", (await alice.until("error"))["message"])
        room = self.room["room"]
        for message in ({"type": "join", "room": room}, {"type": "resume", "room": room, "token": "é"},
                        {"type": "join", "room": "NOPE"}, {"type": "create", "rule": ["x"]},
                        {"type": "fire", "cell": 1}, [], 3):
            stranger = Player(await self.client.ws_connect("/ws"), None)
            await stranger.socket.send_json(message)
            self.assertFalse((await stranger.until("error"))["entered"])
        await stranger.socket.send_str("not json")
        await stranger.until("error")

    async def test_other_sites_cannot_open_a_game(self):
        own = f"http://{self.client.host}:{self.client.port}"
        await (await self.client.ws_connect("/ws", headers={"Origin": own})).close()
        for origin in ("https://evil.example", "null", own + "1"):
            with self.subTest(origin), self.assertRaises(WSServerHandshakeError) as refused:
                await self.client.ws_connect("/ws", headers={"Origin": origin})
            self.assertEqual(refused.exception.status, 403)

    async def test_one_address_cannot_take_every_place(self):
        with patch.object(server, "MAX_ROOMS_EACH", 2), patch.object(server, "MAX_SOCKETS_EACH", 3):
            players = [Player(await self.client.ws_connect("/ws"), None) for _ in range(3)]
            with self.assertRaises(WSServerHandshakeError) as refused:
                await self.client.ws_connect("/ws")
            self.assertEqual(refused.exception.status, 503)
            for player in players[:2]:
                await player.send(type="create", rule="classic")
                await player.until("entered")
            await players[2].send(type="create", rule="classic")
            self.assertIn("your network", (await players[2].until("error"))["message"])
            await players[2].socket.close()
            await (await self.client.ws_connect("/ws")).close()  # its place is free again

    async def test_idle_and_flooding_connections_are_closed(self):
        with patch.object(server, "ENTER_SECONDS", 0.1):
            idle = await self.client.ws_connect("/ws")
            await idle.receive(timeout=5)
            self.assertEqual(idle.close_code, 4001)
        flood = await self.client.ws_connect("/ws")
        for _ in range(server.MESSAGE_BURST + 5):
            await flood.send_str("{}")
        while not flood.closed:
            await flood.receive(timeout=5)
        self.assertEqual(flood.close_code, 4002)

    def test_the_proxy_names_the_visitor_and_not_the_visitor(self):
        class Request:
            def __init__(self, remote, forwarded=""):
                self.remote, self.headers = remote, {"X-Forwarded-For": forwarded}

        self.assertEqual(server.client_of(Request("", "1.1.1.1, 203.0.113.9")), "203.0.113.9")
        self.assertEqual(server.client_of(Request("203.0.113.9", "1.1.1.1")), "203.0.113.9")
        self.assertEqual(server.client_of(Request("", "2001:db8::1")), server.client_of(Request("", "2001:db8::2")))
        self.assertEqual(server.client_of(Request("", "nonsense")), "unknown")

    async def test_pages_have_security_headers(self):
        for path in ("/", "/app.js", "/vendor/paillier-bigint-3.4.3.min.js"):
            response = await self.client.get(path)
            self.assertEqual(response.status, 200)
            self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
        missing = await self.client.get("/nothing")
        self.assertEqual(missing.status, 404)
        self.assertIn("default-src 'self'", missing.headers["Content-Security-Policy"])
        self.assertNotIn("aiohttp", missing.headers["Server"])


if __name__ == "__main__":
    unittest.main()
