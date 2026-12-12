from contextlib import ExitStack

from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.db import transaction
from django.test import SimpleTestCase

from siliconie.kernel import push, registry
from siliconie.kernel.testing import LayerTests, TokenAuthentication

from siliconie.realtime.domain import rules
from siliconie.realtime.asgi import application


class Layers(LayerTests):
    package = "siliconie.realtime"


class Rules(SimpleTestCase):
    def test_a_push_is_a_small_named_envelope(self):
        self.assertEqual(rules.envelope("thread.message", {"seq": 3}), {"kind": "thread.message", "data": {"seq": 3}})
        for kind in ("message", "Thread.message", "thread."):
            with self.assertRaises(rules.Unpushable):
                rules.envelope(kind, {})
        with self.assertRaises(rules.Unpushable):
            rules.envelope("thread.message", {"body": "x" * 20000})


class Live(SimpleTestCase):
    databases = {"default"}  # signing in and closing connections touch it, as in the app

    def setUp(self):
        self.tokens = TokenAuthentication()
        stack = ExitStack()
        stack.enter_context(registry.use("kernel.authentication", self.tokens))
        self.addCleanup(stack.close)
        self.app = application()

    def connect(self, headers=(), origin="http://app.example.com"):
        sent = [(b"origin", origin.encode())] if origin else []
        return WebsocketCommunicator(self.app, "/ws/v1/", headers=[*sent, *headers])

    async def ready(self, communicator):
        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        self.assertEqual(await communicator.receive_json_from(), {"type": "ready"})

    async def test_people_hear_their_own_pushes_and_nobody_elses(self):
        asha_token, asha = self.tokens.issue()
        juma_token, juma = self.tokens.issue()
        mine = self.connect([(b"authorization", f"Bearer {asha_token}".encode())])
        theirs = self.connect([(b"cookie", f"siliconie_session={juma_token}; other=1".encode())])
        await self.ready(mine)
        await self.ready(theirs)

        def change():
            with transaction.atomic():
                push([asha.id, asha.id], "thread.message", {"thread": "t1", "seq": 4})

        await sync_to_async(change)()
        self.assertEqual(await mine.receive_json_from(),
                         {"type": "push", "kind": "thread.message", "data": {"thread": "t1", "seq": 4}})
        self.assertTrue(await mine.receive_nothing())
        self.assertTrue(await theirs.receive_nothing())
        await mine.send_json_to({"type": "ping"})
        self.assertEqual(await mine.receive_json_from(), {"type": "pong"})
        await mine.disconnect()
        await theirs.disconnect()

    async def test_no_session_or_another_site_is_refused(self):
        nobody = self.connect()
        connected, code = await nobody.connect()
        self.assertEqual((connected, code), (False, 4401))
        token, _ = self.tokens.issue()
        elsewhere = self.connect([(b"authorization", f"Bearer {token}".encode())], origin="https://evil.example")
        connected, _ = await elsewhere.connect()
        self.assertFalse(connected)

    async def test_a_session_that_ends_closes_the_connection_at_the_next_ping(self):
        token, _ = self.tokens.issue()
        live = self.connect([(b"authorization", f"Bearer {token}".encode())])
        await self.ready(live)
        del self.tokens.tokens[token]
        await live.send_json_to({"type": "ping"})
        self.assertEqual((await live.receive_output())["code"], 4401)
